import { useEffect, useRef } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { approach } from "../lib/pointerDent";
import { MeshSurfaceSampler } from "three/examples/jsm/math/MeshSurfaceSampler.js";
import { regionFromMesh, type RegionId } from "../data/regulators";
import { crater } from "../lib/crater";
/* IMPORTED RATHER THAN NAMED BY PATH, so the build puts a content hash in its
   URL. It used to sit in public/ and ship as a literal "/models/globe.glb",
   which meant the name never changed when the mesh did - and the server gives
   unhashed assets a day of max-age and a week of stale-while-revalidate, on the
   reasoning that models change about never. The first time one did, the new
   code went live against the old planet for everyone holding a cached copy.
   Under here the URL changes whenever the bytes do. */
import globeUrl from "../models/globe.glb?url";
// Built by tools/blender/holo_globe.py, the same way.
import holoUrl from "../models/holo_globe.glb?url";
import { hologram } from "../lib/hologram";
import { setQuietZone } from "../lib/latticeQuiet";
/* The third look (lib/sharpen): built by tools/blender/holo_sharp_globe.py,
   both files - rerun it, never hand-edit. The GLB is meshopt-compressed. */
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";
import { sharpen } from "../lib/sharpen";
/* The hex planet, an egg itself since the third look became the default. */
import { hexGlobe } from "../lib/hexGlobe";
import { hexPlate } from "../lib/holoCells";
import { holoTear } from "../lib/holoTear";
import hexGlobeUrl from "../models/holo_hexglobe.json?url";
import sharpUrl from "../models/holo_sharp_globe.glb?url";

/**
 * The globe: a hex-tiled Earth you can throw, that coasts to a stop upright,
 * and whose continents each answer for a regulator.
 *
 * ---- Where the mesh comes from ----
 *
 * Modelled in Blender (`tools/blender/globe.blend`) and exported to
 * `public/models/globe.glb`. It is the dual of a subdivided icosphere - a
 * Goldberg polyhedron - so the sphere is genuinely tiled in hexagons, with the
 * twelve pentagons a sphere can never avoid. Each cell is inset, which is what
 * leaves the dark line between plates; land cells are raised and thickened.
 *
 * ---- THE OCEAN IS PLATED AGAIN, AND IT IS A MERGE OF TWO EXPORTS ----
 *
 * The sea spent a while as one smooth shell. That was the right trade when the
 * land was coarse - the plates were three quarters of the mesh and bought no
 * definition - but it stopped being right once the crust could be pressed in:
 * a smooth shell dents as a smooth dish, and it sat next to land denting as
 * facets, which read as a fault rather than as a material.
 *
 * So the current GLB is the finer land, Israel and the Middle East from the
 * second export, with `Globe_Ocean` and `Globe_Core` carried back across from
 * the first (c8e57a5). Both oceans happened to sit at exactly radius 1 with no
 * node transforms, so nothing needed scaling or re-origining. It costs about
 * 138KB over the smooth version.
 *
 * `Globe_Core` came with it because it is not optional: see the note where its
 * material is built.
 *
 * The important part of that export is the NAMES. Each continent is its own
 * object, `Globe_NorthAmerica` and so on, so selection is a raycast against a
 * mesh rather than a coastline lookup at runtime: the geography was decided
 * once, in Blender, and this file never has to know where Brazil is.
 *
 * ---- Turning it ----
 *
 * Drag adds angular velocity rather than setting the angle, and the velocity
 * outlives the pointer. That is the difference between a model you are
 * scrubbing and an object you have thrown, and it is the same rule the parts
 * field on the landing page follows.
 *
 * It coasts to a stop ON ITS AXIS. Yaw decays to nothing, but pitch is always
 * eased back to a fixed tilt, so however wildly it is spun the globe rights
 * itself. A ball that stops at whatever angle it was left at reads as broken,
 * and a reader who has lost the poles cannot find anything again.
 *
 * ---- What is deliberately not here ----
 *
 * No zoom and no roll. Two axes is all the object needs, and a third control
 * would mean a reader can put it somewhere they cannot get back from.
 */

const HOLO = 0x00c4ff;

/** Emissive strength per state. The gap between DIM and SELECTED is what
 *  carries the selection; hover sits between them so it reads as an offer
 *  rather than as a choice already made. */
const EMIT = { REST: 0.38, HOVER: 0.85, SELECTED: 1.6, DIM: 0.14 };
/* Israel is two cells - about fifteen pixels - so it cannot compete for
   attention on area the way a continent does. It gets a brighter rest state and
   a floor it never dims below, because "you are here" should be legible before
   anyone clicks anything. The ring below does the rest of that work. */
const HOME: RegionId = "Israel";
const HOME_EMIT = { REST: 1.05, DIM: 0.6 };

/* A mesh that answers to a region but is not that region — the Middle East,
   which selects Asia — is drawn at this share of whatever Asia is doing. Held
   below 1 so it reads as its own territory at every state rather than only
   existing in the scene graph, and held well above 0 so that selecting Asia
   still visibly claims it. */
const SECONDARY = 0.62;

/** Resting tilt, so the globe never presents a dead-on equator. */
const PITCH_REST = 0.19;
/* 66 degrees. It has to clear the northernmost continent centre - Europe's is
   around 55N - or selecting Europe stops short of centring it. Short of 90 so
   the reader can never drag the globe onto its pole and lose the horizon. */
const PITCH_LIMIT = 1.15;

/** Per-frame velocity decay, and the speed below which a spin has stopped. */
const DECAY = 0.945;
const STILL = 0.00035;
/** Idle drift, resumed once the reader has let go and it has settled. */
const IDLE = 0.0013;

/** A drag shorter than this many pixels is a click, not a throw. */
const CLICK_SLOP = 6;
/** The same allowance for a fingertip, which rolls further than a mouse does
 *  while being held still. At CLICK_SLOP a tap on a continent was as likely to
 *  be read as a throw, and the region never got chosen. */
const TOUCH_SLOP = 14;

/* THE HALO HAS TO FIT IN FRAME, and the arithmetic for that is not the obvious
   one. A sphere of radius r at distance d does not project to r against the
   frustum's half-width; its SILHOUETTE subtends asin(r/d), which is larger. The
   first version compared r against d*tan(halfFOV), concluded that 1.13 at 3.4
   fitted, and shipped a halo whose real extent was 19.41 degrees inside a 19
   degree half-angle - cut off flat, top and bottom, at every desktop size.

   So the distance is no longer a number typed here. It is solved on each resize
   from whichever half-angle is the tighter one for the current canvas, which
   also retires the old narrow-screen special case: portrait is simply where the
   horizontal angle binds instead of the vertical. */
const FOV = 38;
const HALO_R = 1.1;
/** Slack between the halo's silhouette and the frustum edge. Small, because it
 *  is paid for directly out of how large the globe can be drawn. */
const FIT_MARGIN = (0.75 * Math.PI) / 180;

/** How far out from the planet's middle the frame keeps room to the sides: the
 *  lens over Israel stands this far out when Israel is near the edge. */
const SIDE_REACH = 1.4;

/* ---- THE HOLOGRAM (lib/hologram, the second egg) ----
   At rest the globe is the pure hex planet. Switched on, a scan line climbs up
   through the planet: below the line the planet is light (holo_globe.glb), above it the hex plates
   still stand, until the whole globe has been rebuilt. Off, it runs back down.

   SWEEP_LO/HI are where the line starts and stops in world y: just outside the
   planet, so the first and last frames show nothing half-cut. */
const HOLO_MS = 1800;
const SWEEP_LO = -1.12;
const SWEEP_HI = 1.12;
/** The hologram's land at rest. Chosen, hovered and dimmed regions scale off
 *  it by the hex plates' own EMIT ratios, taken to HOLO_RESPONSE: additive
 *  light saturates, and the plates' full 4x for a chosen region burned a
 *  continent to flat white. */
const HOLO_LAND = 1.15;
const HOLO_RESPONSE = 0.6;
/** THE HOLOGRAM'S PULSE, as GLSL: one wave every lit part of it breathes by.
 *  `seed` staggers the land pixels against each other; the grid's
 *  lines all pass the same constant (HOLO_SYNC), which is what makes them
 *  brighten and fade TOGETHER. */
const holoPulse = (seed: string) =>
  `(0.78 + 0.22 * sin(uTime * (1.3 + 2.4 * ${seed}) + ${seed} * 43.0))`;
const HOLO_SYNC = "0.5";

/* ---- THE SHARPENING HOLOGRAM (lib/sharpen, the third egg) ----
   The planet loaded the way the landing's "How it works" objects load
   (JourneyHologram). The same scan line as the hologram's climbs through the
   planet - but what it leaves below it is the planet in tiny glowing HEX
   CELLS (holo_hexglobe.json: a Goldberg sphere finer than the crust, land
   cells bright and sea cells faint, each lit at its rim and breathing on its
   own clock). It stands so for SHARP_HOLD; then a second line climbs through
   it, and below that line it has SHARPENED into smooth light
   (holo_sharp_globe.glb): a skin lit at its silhouette and crossed by scan
   lines, crisp coastlines, the borders fainter, the graticule, the land a
   faint surface. Off, the scan line runs back down, as the hologram's does.

   Only one hologram at a time: they rebuild the same planet, so switching one
   on puts the other out (lib/sharpen), and each waits for the other to have
   gone back down before it climbs - they share the crust's clip plane. */
const SHARP_MS = HOLO_MS;
const SHARP_HOLD = 600;
const SHARP_CONVERT_MS = 1100;
/* THE DEFAULT GLOBE LOADS IN ORDER: the planet climbs, sharpens, and the home
   ring comes LAST, over RING_IN_MS (frame loop, and `ringHeld`). */
const RING_IN_MS = 600;
/* THE SHARPENING HOLOGRAM'S PULSE, as GLSL: slower than the hologram's (a
   breath every ~3.9s against its 2.5s) and reaching a little higher (1.18 at
   the peak against 1.0). `SHARP_WAVE` is its 0..1 phase; the country borders
   and the state lines ride it - revealed at the peak, all but gone at the
   trough - and everything else breathes by `SHARP_PULSE`. */
const SHARP_WAVE = "(0.5 + 0.5 * sin(uTime * 1.6 + 1.1))";
const SHARP_PULSE = `(0.72 + 0.46 * ${SHARP_WAVE})`;
/** The coastlines at rest; chosen and hovered regions scale off it as the
 *  hologram's land does (HOLO_RESPONSE). */
const SHARP_COAST = 1.2;
/** The interference's reach (lib/holoTear), as a share of the planet's
 *  radius on screen, and never under this many CSS px. */
const SHARP_TEAR = 0.2;
const SHARP_TEAR_MIN = 44;
/* ---- THE CRATER ----
   For anyone who finds the globe hidden in one cell of the hex lattice (THE
   GLOBE CELL in HexField): the cursor resting on the sphere pushes the hex
   crust inward, and the field beneath shows through the hole. The crust never
   opens and nothing leaves it.

   HOVER, NOT A BUTTON. Pressing and dragging are one gesture on this canvas, so
   opening the crust on pointerdown quietly took the left button away from
   spinning the globe.

   THE DISPLACEMENT IS ALONG `normalize(position)`, NOT ALONG `normal`, and that
   is not a preference. This GLB carries POSITION and nothing else - which is
   what let its vertices merge, and why the land is flat-shaded (see the note in
   the loader). GLSL declares `attribute vec3 normal` whether or not the
   geometry supplies one, so `transformed -= normal * ...` would COMPILE
   CLEANLY AND MOVE NOTHING: no error, no crater, no clue. The globe is centred
   on the origin, so the normalized position is the outward normal anyway.

   It is also the better vector even where a real normal exists. The land plates
   are extruded prisms; a face normal would shear their side walls sideways,
   where a radial one carries each plate in whole and it keeps its thickness. */

/** How wide the wound is: a chord across the surface, in globe radii.
 *
 *  WIDTH AND DEPTH ARE ONE DECISION, AND THE RATIO IS THE WHOLE OF IT. The
 *  crust is rigid tiles, and what tears them apart is not how deep the wound
 *  goes but how fast the falloff changes ACROSS a tile. Differential
 *  displacement over a plate goes as depth * |dw/dtheta| * plateSize, and
 *  working the smoothstep through gives |dw/dtheta| of about 2.12 / chord - so
 *  the tearing scales with DEPTH DIVIDED BY CHORD and nothing else.
 *
 *  That ratio has been 0.65 (a shallow dish, which read as swelling rather than
 *  pressing), then 1.36 (steep, which read as a hole and tore open glitch gaps
 *  between the tiles). 0.16 over 0.42 is 0.38: about a third of the shear of
 *  the steep version, and half that of the dish that came before it.
 *
 *  0.42 puts the cap at 24.3 degrees, a little over 4% of the sphere. */
const CRATER_CHORD = 0.42;
/** What the shader is actually given, which is NOT that number.
 *
 *  The falloff compares against `1 - dot(u, dir)`, and that is a VERSINE rather
 *  than a length: for a small angle it goes as half the angle squared. Handing
 *  it the chord directly asks for a crater about forty degrees wide - a bite
 *  out of the planet rather than a wound - so the conversion happens here,
 *  once, where the number above can stay in units a person can picture. */
const CRATER_W = (CRATER_CHORD * CRATER_CHORD) / 2;
/** How far the floor sinks, in radii.
 *
 *  THIS HAS TO STAY WELL ABOVE THE PARTICLE INSET. The field rests just under
 *  the crust; the only reason any of it becomes visible is that the floor sinks
 *  past it. Bring these two together and the egg silently does nothing.
 *
 *  0.16 puts the floor at 0.84 of the radius. Shallower than it was, because
 *  depth is the numerator of the tearing ratio above - but the wound is wider
 *  to match, so it is a broader dish rather than a smaller one.
 *
 *  IT COSTS A STRICTER CUT FOR THE DUST AND GAINS MORE OF IT ANYWAY. A mote
 *  shows once CRATER_DEPTH * weight clears FIELD_INSET, which at 0.16 needs a
 *  weight of 0.5 rather than the 0.27 a deep floor allowed. That is a smaller
 *  SHARE of a much larger cap, and the water it opens onto grows rather than
 *  shrinks - so FIELD_INSET stays where it is. */
const CRATER_DEPTH = 0.16;
/** Opening is snappier than closing, per the brief: pressure is sudden and the
 *  shell recovers. Both are per 60Hz frame, like every other rate in this file.
 *
 *  THESE ARE SET FROM THE DURATIONS THE BRIEF ASKS FOR rather than picked by
 *  feel, because an approach rate does not read as a time. An exponential at
 *  `k` is within a thousandth after ln(1000)/-ln(1-k) frames: 0.28 arrives in
 *  about 21 frames and 0.19 in about 33, which at 60Hz is the 0.35s open and
 *  0.55s close the brief specifies. The first pair tried here closed in 1.2s,
 *  which felt like the crust was sticky rather than springy. */
const CRATER_OPEN = 0.28;
const CRATER_SHUT = 0.19;
/** How fast the hole slides to a new bearing, so it follows the pointer rather
 *  than teleporting between frames. */
const CRATER_TURN = 0.3;

/* ---- THE BUDGET GUARD ----
   An easter egg is the last thing on the page entitled to a frame. If the
   machine cannot carry it, it thins the cloud, and if that is not enough it
   withdraws the egg and the globe goes back to being a globe.

   IT ONLY COUNTS WHILE THE CRATER IS OPEN, and that is the whole of getting it
   right. The globe decodes a 774KB mesh, compiles its shaders and lays out the
   page on the way in, and every one of those frames is far over budget. A
   counter running from mount would retire the egg before anyone could find it,
   for reasons that have nothing to do with the egg.

   IT ALSO COUNTS DOWN. A single hitch - a collection, a tab coming back, a
   screenshot being taken - is not a slow machine, and a guard that only
   accumulates would eventually fire on any session left open long enough. */

/** A frame this long is over budget, in milliseconds. */
const SLOW_MS = 28;
/** Net slow frames before the cloud is halved, and before the egg gives up. */
const SLOW_TRIM = 20;
const SLOW_STOP = 45;

/** The uniforms both variants declare. */
const CRATER_DECL = [
  "uniform vec3  uCraterDir;",
  "uniform float uCraterRadius;",
  "uniform float uCraterDepth;",
  "varying float vCraterW;",
].join("\n");

/* ---- WHY THE FLOOR HAS TO BE DARKENED BY HAND ----
   The land is EMISSIVE: `paint` drives emissiveIntensity and the three lights
   exist only to keep the unlit side off black. A surface that emits does not
   dim as it tilts away or recedes, so a dent in this material has NO shading
   gradient whatsoever - geometry alone, at any depth, reads as plates being
   smeared rather than as a hole. That was measured, not guessed: narrowing and
   deepening the crater changed the deformed area from 296px across to 187, and
   changed nothing about whether it looked like a pit.

   IT CANNOT BE DONE THROUGH `emissiveIntensity`. That is one value for a whole
   material, and a continent is one mesh - turning it down would darken the
   whole of Africa rather than the wound in it. The crater is a region inside
   each mesh, so the only place that knows about it is the fragment stage. */
const CRATER_DECL_FRAG = [
  "uniform float uCraterShade;",
  "uniform float uCraterFloor;",
  "varying float vCraterW;",
].join("\n");

/** Spliced where `totalEmissiveRadiance` and `diffuseColor` are both live and
 *  the lighting has not run yet, so the darkening carries through both the
 *  emission and the lit contribution.
 *
 *  SCALED BY HOW OPEN THE CRATER IS, and that is not optional: the weight is
 *  pure geometry and sits at 1 in the middle of the cap whether or not anything
 *  has been pressed, so without `uCraterShade` the globe would wear a permanent
 *  dark blotch wherever the aim happened to rest. */
const CRATER_SHADE = [
  "  float craterShade = mix(1.0, uCraterFloor, clamp(vCraterW * uCraterShade, 0.0, 1.0));",
  "  totalEmissiveRadiance *= craterShade;",
  "  diffuseColor.rgb *= craterShade;",
].join("\n");

/** The falloff itself. `craterWgt` is 1 at the centre of the wound and eases to
 *  0 at its rim.
 *
 *  Written as an ASCENDING smoothstep by hand rather than as
 *  `smoothstep(uCraterRadius, 0.0, d)`. The descending form reads better and is
 *  undefined behaviour: GLSL specifies `smoothstep` only for edge0 < edge1, and
 *  it happens to work on the drivers anyone would test on. */
/* ---- THE CRUST DENTS PER VERTEX, AND RIGID TILES WERE THE WRONG ANSWER ----
   Tiles sheared on the slope of the wound - a tile's far edge sinking further
   than its near edge - prises the inset gaps open, and the interior shows
   through. The obvious cure was to move each tile as a unit. It was tried, in
   two forms, and both were worse: sliding each tile down its own radius makes
   the whole cap converge on the globe's centre and pile up, and sliding them
   all along the crater's axis did not measurably change it either. Both left a
   collapsed hole rather than a bowl.

   THE REAL FAULT WAS NEVER THE TILE MOTION. It was what stood behind the land.
   The sea used to be one continuous shell, which backed every land plate, so a
   bowl in dry land showed nothing underneath however much its gaps opened.
   Plating the ocean took that backing away - and there is no ocean under a
   continent at all - so the gaps started showing the core.

   Which is why the crust simply dents per vertex again, and the fix lives on
   the core instead: it stays dark under land, and lights only out at sea, where
   something showing through the gaps is the point rather than a fault. */
const CRUST_FALLOFF = [
  "  vec3  craterOut = normalize(position);",
  "  float craterS   = dot(craterOut, uCraterDir);",
  "  float craterT   = clamp((uCraterRadius - 1.0 + craterS) / uCraterRadius, 0.0, 1.0);",
  "  float craterWgt = craterT * craterT * (3.0 - 2.0 * craterT);",
  "  vCraterW = craterWgt;",
].join("\n");

/** The core keeps the old per-vertex path: it is one closed sphere with no
 *  tiles to keep rigid, and it carries no plate attribute at all. */
const CORE_DECL = [CRATER_DECL, "varying vec3  vCorePos;"].join("\n");

const CORE_FALLOFF = [
  "  vec3  craterOut = normalize(position);",
  "  float craterS   = dot(craterOut, uCraterDir);",
  "  float craterT   = clamp((uCraterRadius - 1.0 + craterS) / uCraterRadius, 0.0, 1.0);",
  "  float craterWgt = craterT * craterT * (3.0 - 2.0 * craterT);",
  "  vCraterW = craterWgt;",
  // Undisplaced, so the lattice is painted ON the shell and travels with it
  // rather than swimming across it as the wound opens.
  "  vCorePos = position;",
].join("\n");

/* ---- WHAT IS INSIDE THE PLANET ----
   A meridian-and-parallel cage, which is the same figure as the secret glyph
   that opens the egg: what you go looking for in the wallpaper is what you find
   under the crust.

   IT IS OUT UNTIL THE WOUND OPENS. This shell is also what shows through every
   inset gap between every tile on the globe, so a lattice lit at full strength
   would put a glowing seam around all 4,588 of them. It used to sit at a tenth
   at rest, which drew faint meridians and parallels across the whole planet;
   those were taken off the resting hex globe on 2026-09-28 - the grid is the
   HOLOGRAM's figure now, and the plates read cleaner without it. It still
   lights, fully, inside a crater.

   The line width is taken from the screen-space derivative of the underlying
   coordinate rather than of its fractional part - the fract seam would spike
   the derivative and leave a hairline crack down one meridian. */
const CORE_DECL_FRAG = [
  "uniform float uCraterShade;",
  "uniform vec3  uLattice;",
  "varying float vCraterW;",
  "varying vec3  vCorePos;",
].join("\n");

const CORE_LATTICE = [
  "  vec3  cp   = normalize(vCorePos);",
  "  float glat = asin(clamp(cp.y, -1.0, 1.0)) * 9.0 / 3.14159265;",
  "  float glon = atan(cp.z, cp.x) * 12.0 / 6.28318531;",
  "  float llat = abs(fract(glat + 0.5) - 0.5) / max(fwidth(glat), 1e-5);",
  "  float llon = abs(fract(glon + 0.5) - 0.5) / max(fwidth(glon), 1e-5);",
  "  float cage = 1.0 - smoothstep(0.0, 1.3, min(llat, llon));",
  /* EVERYWHERE, LAND AND SEA ALIKE. It was briefly masked to water, on the
     reasoning that rock should not show a cage - but the cage is not the
     trouble. It reads as scaffolding standing behind the tiles, which is fine
     over a continent; what must not happen is the tiles themselves tearing
     open. The land/sea difference is the water, not the lattice: only the sea
     gets the drifting motes, and that is settled by where they are sampled. */
  "  totalEmissiveRadiance += uLattice * cage * (2.6 * vCraterW * uCraterShade);",
].join("\n");

/** The core's displacement: straight down its own radius. It is one smooth
 *  closed shell, so sinking every vertex toward the centre dishes it correctly
 *  and keeps it clear of the crust above. */
const CRATER_PUSH = "  transformed -= craterOut * uCraterDepth * craterWgt;";


/* ---- WHAT IS UNDER THE CRUST ----
   A cloud resting just inside the shell. It is invisible until the crust sinks
   past it, which is the whole trick: nothing is revealed, something is simply
   no longer covered. That is also why FIELD_INSET has to stay well under
   CRATER_DEPTH - see the note there. */

/* ---- HOW MANY MOTES ACTUALLY SHOW, WHICH IS NOT HOW MANY THERE ARE ----
   Worth the arithmetic, because the first pass of this was invisible and looked
   for all the world like a bug.

   The cloud is spread over the OCEAN - not the whole sphere - and the wound is
   a 24.3 degree cap. The depth test then cuts that down: a mote only clears the
   crust where the floor has sunk past the inset it rests at, which needs
   CRATER_DEPTH * weight > FIELD_INSET, or a weight above 0.5. That is a 17
   degree cap, about 2% of the sphere, so a couple of hundred motes of six
   thousand are on screen at once.

   NEITHER WIDENING NOR NARROWING THE CRATER CHANGES THE DENSITY: the footprint
   and the area it is drawn over move together, so the motes per pixel are the
   same at any size of hole - a wider wound simply shows more of them over more
   screen. That density is N / (4 pi R^2) in pixels, so the only cheap lever is
   how big each one is drawn. Hence the point size below, which is larger than
   the brief's 1.4-2.2: at that size the motes cover under 2% of the hole and
   read as dirt on the screen. */

/** Enough to read as dust, few enough to integrate on the CPU every frame. */
const FIELD_N = 6000;
/** For a coarse pointer or a small machine. */
const FIELD_N_LIGHT = 2500;
/** How far under the shell the cloud rests, in radii. */
const FIELD_INSET = 0.08;
/** Spring back to the rest pose, damping, and the curl that keeps it alive.
 *  Per 60Hz frame, like everything else here.
 *
 *  TUNED TO READ AS WATER RATHER THAN AS DUST. A stiff spring with heavy
 *  damping snaps every mote back to its own spot, which reads as jitter - a
 *  field of things vibrating in place. Slackening the spring and letting the
 *  motion persist turns it into drift: motes wander, carry momentum, and take a
 *  while to settle, which is what a fluid looks like. The curl is already a
 *  cross product with the radius, so it pushes ALONG the shell rather than
 *  through it, and a bigger one now reads as current instead of noise. */
const FIELD_SPRING = 0.012;
const FIELD_DAMP = 0.965;
const FIELD_CURL = 0.0026;
/** Speed that counts as "fully lit", so brightness reads as motion. */
const FIELD_SPEED = 26;

/** A seeded generator, so the cloud is the same cloud on every visit.
 *
 *  NOT `Math.random`. The lattice on every page of this site argues the case
 *  already: a background that re-scatters each time it is opened reads as
 *  noise, and this one is a background that happens to be inside a planet. */
function mulberry32(seed: number): () => number {
  let a = seed;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** The cloud's own shader. It recomputes the SAME falloff the crust uses, from
 *  the particle's CURRENT position rather than its rest pose - which is what
 *  makes "only visible in the wound" stay true for a mote that drifts out of
 *  one. */
const FIELD_VERT = [
  "uniform vec3  uCraterDir;",
  "uniform float uCraterRadius;",
  "uniform float uPixelRatio;",
  "attribute float aSpeed;",
  "varying float vW;",
  "varying float vSpeed;",
  "void main() {",
  "  vec3  u = normalize(position);",
  "  float s = dot(u, uCraterDir);",
  "  float t = clamp((uCraterRadius - 1.0 + s) / uCraterRadius, 0.0, 1.0);",
  "  vW = t * t * (3.0 - 2.0 * t);",
  "  vSpeed = aSpeed;",
  "  vec4 mv = modelViewMatrix * vec4(position, 1.0);",
  // Larger than the brief asks for, and the note at FIELD_N says why: at 2px a
  // hundred motes in the hole are indistinguishable from nothing.
  "  gl_PointSize = mix(3.5, 6.0, aSpeed) * uPixelRatio;",
  "  gl_Position = projectionMatrix * mv;",
  "}",
].join("\n");

const FIELD_FRAG = [
  "uniform vec3 uCold;",
  "uniform vec3 uHot;",
  "varying float vW;",
  "varying float vSpeed;",
  "void main() {",
  /* Fade in over the rim rather than popping on at a threshold. It STARTS below
     the weight the depth test cuts at (~0.27), so the crust itself decides what
     is hidden and this only softens the edge - two gates at the same value
     would have taken the same motes out twice and narrowed the hole. */
  "  float a = smoothstep(0.20, 0.42, vW);",
  "  if (a <= 0.002) discard;",
  // Round, because a square mote reads as a glitch at two pixels.
  "  vec2 d = gl_PointCoord - 0.5;",
  "  if (dot(d, d) > 0.25) discard;",
  "  gl_FragColor = vec4(mix(uCold, uHot, vSpeed), a);",
  "}",
].join("\n");

type Props = {
  selected: RegionId | null;
  onSelect: (id: RegionId | null) => void;
  onHover?: (id: RegionId | null) => void;
  onReady?: () => void;
};

export function RegulatoryGlobe({ selected, onSelect, onHover, onReady }: Props) {
  const hostRef = useRef<HTMLDivElement>(null);

  /* The scene is built once and never rebuilt; props reach it through refs so
     that selecting a continent does not tear down a WebGL context. */
  const selectedRef = useRef(selected);
  selectedRef.current = selected;
  const onSelectRef = useRef(onSelect);
  onSelectRef.current = onSelect;
  const onHoverRef = useRef(onHover);
  onHoverRef.current = onHover;
  const onReadyRef = useRef(onReady);
  onReadyRef.current = onReady;

  /* Set by the scene, read by the effect below that reacts to `selected`. */
  const faceRegion = useRef<((id: RegionId | null) => void) | null>(null);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;

    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(FOV, 1, 0.1, 100);
    camera.position.set(0, 0, 3.5); // size() sets this before the first frame

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    // Capped at 2: past that the cost is real and the difference is not.
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.15;
    host.appendChild(renderer.domElement);
    const el = renderer.domElement;
    el.style.display = "block";
    el.style.width = "100%";
    el.style.height = "100%";
    el.style.touchAction = "none"; // the drag is handled here, not by the page
    el.style.cursor = "grab";

    /* THE CRATER'S VETO LIVES HERE, because this is the only place that knows
       whether the effect could run at all - a WebGL context was obtained above,
       and reduced motion is read below. The glyph that opens it is drawn by the
       page and knows none of that.

       It is also what scopes the egg to this route without anything having to
       know about routing: the globe is lazy and Agencies is the only page that
       mounts it, so the crater cannot be armed before this line runs or after
       the cleanup withdraws it.

       THREE VETOES, ONE RULE. Reduced motion; the frame budget running out
       (`craterSpent`, below); and the hologram being up. The crater dents the
       hex crust, and in hologram mode there is no crust showing to dent - the
       egg would arm and do nothing, which reads as broken. So while the
       hologram is on the crater is withdrawn (which also puts it out, and
       takes its cell out of the lattice), and it comes back when the hologram
       goes. */
    let craterSpent = false;
    /* The third egg (lib/sharpen) is a hologram too, with no crust showing to
       dent, so it withdraws the crater exactly as the hologram does. */
    const syncCrater = () =>
      crater.allow(!reduce && !craterSpent && !hologram.get() && !sharpen.get());
    syncCrater();
    const offHologram = hologram.subscribe(syncCrater);
    const offSharpen = sharpen.subscribe(syncCrater);
    /* The two holograms rebuild the same planet: one at a time. Switching
       either on puts the other out. */
    const offHoloForSharp = hologram.subscribe(() => {
      if (hologram.get()) sharpen.set(false);
    });
    const offSharpForHolo = sharpen.subscribe(() => {
      if (sharpen.get()) hologram.set(false);
    });

    /* ---- THE DEFAULT LOOK ----
       The sharpening hologram is the globe the page loads with
       (2026-09-30), and the other two are the eggs: the square hologram
       (lib/hologram) and the hex planet (lib/hexGlobe), which is simply every
       switch off. Three rules keep that true:

       - switching the hex planet on puts both holograms out, and either
         hologram coming up puts the hex planet away;
       - whenever all three are off - an egg switched off by its own cell - the
         planet goes back to the default rather than to the hex crust, which
         would otherwise hand out the egg without its cell;
       - until the default has arrived the crust is not drawn at all (the
         BOOT VEIL, in the frame loop), so the page never shows the hex planet
         first and then climbs over it.

       The crater is untouched by any of this and ends up where it belongs: it
       dents the crust, so `syncCrater` already allows it only while neither
       hologram is up - inside the hex egg. */
    const offHexForHolos = hexGlobe.subscribe(() => {
      if (!hexGlobe.get()) return;
      sharpen.set(false);
      hologram.set(false);
    });
    const offHolosForHex = [hologram, sharpen].map((look) =>
      look.subscribe(() => {
        if (look.get()) hexGlobe.set(false);
      }),
    );
    const toDefault = () => {
      if (disposed) return;
      if (!hologram.get() && !sharpen.get() && !hexGlobe.get()) sharpen.set(true);
    };
    const offDefault = [hologram, sharpen, hexGlobe].map((look) => look.subscribe(toDefault));
    /** Whether the crust is still held back for the default to arrive. Let go
     *  once the planet has sharpened, the moment another look is chosen, or
     *  when the default cannot load - then the hex planet is the globe. */
    let bootVeil = true;
    /** Whether the home ring still waits for the page's first globe: it comes
     *  in last (THE DEFAULT GLOBE LOADS IN ORDER). Let go once that globe has
     *  sharpened, the moment an egg takes over the boot, or when the default
     *  cannot load - each of which leaves a whole planet for it to mark. */
    let ringHeld = true;

    /* The plates are emissive, so the lights only have to keep the unlit side
       from going flat black. A rig that actually lit this would wash out the
       hologram entirely. */
    scene.add(new THREE.AmbientLight(0x2a4a72, 1.1));
    const key = new THREE.DirectionalLight(0x9fd8ff, 1.5);
    key.position.set(-2.5, 2.0, 2.5);
    scene.add(key);
    const rim = new THREE.DirectionalLight(HOLO, 0.7);
    rim.position.set(2.5, -1.0, -2.0);
    scene.add(rim);

    const globe = new THREE.Group();
    /* XYZ, so the matrix is Rx(pitch) * Ry(yaw): the spin happens about the
       globe's OWN polar axis and the tilt is applied to the result. That is
       how a globe on a stand behaves, and it is not a detail - under YXZ the
       tilt comes first, and then centring anything far from the equator needs
       the pole swung most of the way round to the camera rather than a tilt of
       the continent's own latitude. */
    globe.rotation.order = "XYZ";
    scene.add(globe);

    /* NO HALO. The globe had an atmosphere - a glowing shell at HALO_R -
       which the hex planet lost when the hologram arrived, and which the
       hologram then lost too (2026-09-28): a ring of light where a parking
       orbit would be read as decoration around the projection rather than as
       part of it. HALO_R survives only as the radius the framing fits. */

    /* ---- The hologram (see THE HOLOGRAM above) ----
       ONE WORLD-SPACE PLANE CUTS BOTH PLANETS. The hex materials clip away
       everything below it (three keeps the positive side), and the hologram's
       own shader discards everything above it, so at every instant each point
       of the globe is exactly one of the two. World space rather than the
       globe's, because the line climbs straight up however the
       planet happens to be turned. Parked below the globe at rest, where it
       clips nothing. */
    renderer.localClippingEnabled = true;
    const hexClip = new THREE.Plane(new THREE.Vector3(0, 1, 0), -SWEEP_LO);
    /* The navy body's own cut, the other way up: it keeps what is BELOW the
       line. Under the default globe the body climbs with the scan line, so
       the planet's outline is not shown ahead of the climb as a dark disc
       (THE DEFAULT GLOBE LOADS IN ORDER); under the other looks it is parked
       over the top, where it clips nothing - their crust covers the body
       above the line anyway, so they are as they were. */
    const bodyClip = new THREE.Plane(new THREE.Vector3(0, -1, 0), SWEEP_HI + 1);
    const holoUniforms = {
      uSweep: { value: SWEEP_LO },
      uTime: { value: 0 },
      uColor: { value: new THREE.Color(HOLO) },
    };
    /** `back` is how much of this layer shows on the far side of the planet. */
    const holoMat = (strength: number, flicker: boolean, back: number) =>
      new THREE.ShaderMaterial({
        transparent: true,
        depthWrite: false,
        side: THREE.DoubleSide,
        blending: THREE.AdditiveBlending,
        vertexColors: flicker,
        uniforms: {
          ...holoUniforms,
          uStrength: { value: strength },
          uBack: { value: back },
        },
        vertexShader: [
          "varying vec3 vW; varying float vFacing; varying float vSeed;",
          "void main() {",
          "  vW = (modelMatrix * vec4(position, 1.0)).xyz;",
          "  vec4 mv = modelViewMatrix * vec4(position, 1.0);",
          /* Front or back, decided in WORLD space from first principles: the
             way out of the sphere at this point against the way to the eye.
             The planet's centre is the model's origin, wherever the group has
             been turned. (The first version went through normalMatrix and
             came out with the sign reversed - it culled the near side and
             kept the far one, which read as the continents being mirrored.) */
          "  vec3 centre = (modelMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz;",
          "  vFacing = dot(normalize(vW - centre), normalize(cameraPosition - vW));",
          flicker ? "  vSeed = color.r;" : "  vSeed = " + HOLO_SYNC + ";",
          "  gl_Position = projectionMatrix * mv;",
          "}",
        ].join("\n"),
        fragmentShader: [
          "uniform vec3 uColor; uniform float uSweep; uniform float uTime;",
          "uniform float uStrength; uniform float uBack;",
          "varying vec3 vW; varying float vFacing; varying float vSeed;",
          "void main() {",
          "  if (vW.y > uSweep) discard;",
          /* THE FAR SIDE, PER LAYER. The land's back wall showing through
             read as a second map printed backwards over the first, even at a
             sixth - so land and sea dots stop at the limb (uBack 0) and only
             the grid carries on round the back, faintly, which is what keeps
             it reading as a sphere rather than a disc. Softened across the
             limb so a pixel fades out at the edge instead of blinking off. */
          "  float front = smoothstep(-0.02, 0.22, vFacing);",
          "  if (front <= 0.0 && uBack <= 0.0) discard;",
          "  float a = uStrength * mix(uBack, 1.0, front);",
          // Each pixel on its own clock, so a continent shimmers rather than
          // pulsing as one block.
          "  a *= " + holoPulse("vSeed") + ";",
          // The freshly drawn band just under the scan line burns brighter.
          "  a *= 1.0 + 2.2 * (1.0 - smoothstep(0.0, 0.07, uSweep - vW.y));",
          "  gl_FragColor = vec4(uColor * a, a);",
          "}",
        ].join("\n"),
      });
    const holoGroup = new THREE.Group();
    holoGroup.visible = false;
    globe.add(holoGroup);
    /* THE HOLOGRAM'S BODY. The canvas is transparent and the hologram is only
       light, so the page's own hex lattice showed straight through the planet
       - and lit under the cursor, since the lattice follows the pointer
       wherever it is. The hex globe never had this problem: it is opaque. So
       the hologram carries a body in the page's navy, drawn first, which
       covers the lattice behind the sphere while leaving the hologram
       transparent to itself: it writes no depth, so the grid on the far side
       still shows through it. Fades in with the hologram. */
    const holoBody = new THREE.Mesh(
      new THREE.SphereGeometry(1.035, 64, 48),
      new THREE.MeshBasicMaterial({
        color: 0x050b16,
        transparent: true,
        opacity: 0,
        depthWrite: false,
        toneMapped: false,
        clippingPlanes: [bodyClip],
      }),
    );
    holoBody.renderOrder = -2; // before the hologram
    holoBody.visible = false;
    globe.add(holoBody);
    /* The hologram's land, one material per region mesh, so `paint` can light
       and dim continents here exactly as it does the hex plates. The meshes
       are named after globe.glb's (holo_land_Africa ... holo_land_MiddleEast)
       and resolve through the same `regionFromMesh`, alias and all: the
       Middle East answers to Asia, and like its plate it is a SECONDARY. */
    const holoLands: {
      region: RegionId;
      secondary: boolean;
      mat: THREE.ShaderMaterial;
    }[] = [];
    new GLTFLoader().load(holoUrl, (gltf) => {
      if (disposed) return;
      gltf.scene.traverse((o) => {
        if (!(o instanceof THREE.Mesh)) return;
        if (o.name.startsWith("holo_land_")) {
          const key = o.name.slice("holo_land_".length);
          const region = regionFromMesh("Globe_" + key);
          const mat = holoMat(HOLO_LAND, true, 0);
          o.material = mat;
          if (region) holoLands.push({ region, secondary: key !== region, mat });
          return;
        }
        /* The grid is the hologram's structure, and it is the one layer that
           runs round the back. At full strength in front it stood between the
           reader and the continents; at a third behind, the far side all but
           vanished. So: half in front (0.5), and 0.8 of that behind (0.4) -
           a little brighter than it was there, and still a step below the
           near side, which is the depth cue. It pulses with the rest. */
        o.material =
          o.name === "holo_grid"
            ? holoMat(0.5, false, 0.8)
            : holoMat(0.55, false, 0);
      });
      holoGroup.add(gltf.scene);
      // Only now is there a hologram to switch to.
      hologram.allow(true);
    });

    /* The scan line itself: a thin ring round the planet at the sweep's
       height, sized to the sphere's cross-section there. World space, like the
       plane it marks. Seen only while the sweep is under way. */
    const scanRing = new THREE.Mesh(
      new THREE.RingGeometry(0.97, 1.0, 128),
      new THREE.MeshBasicMaterial({
        color: HOLO,
        transparent: true,
        opacity: 0.9,
        side: THREE.DoubleSide,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      }),
    );
    scanRing.rotation.x = -Math.PI / 2;
    scanRing.visible = false;
    scene.add(scanRing);

    /* ---- The sharpening hologram (see THE SHARPENING HOLOGRAM above) ----
       Two lines in world y, as the hologram's is: below `uSweep` the new
       planet is up (the crust's hexClip keeps above it), and below `uConv` it
       has sharpened. The hex cells stand between the two; the sharp layers
       only under `uConv`. Both parked under the planet at rest. */
    const sharpU = {
      uSweep: { value: SWEEP_LO },
      uConv: { value: SWEEP_LO },
      uTime: holoUniforms.uTime,
      uColor: holoUniforms.uColor,
    };
    const sharpGroup = new THREE.Group();
    sharpGroup.visible = false;
    globe.add(sharpGroup);
    /* The sharp layers' one shader, in the hologram's terms (holoMat): the far
       side decided in world space from the planet's centre, `uBack` of each
       layer showing round the back, the pulse, and the freshly sharpened band
       burning brighter. `kind` is how the light lies on it:
         line    steady, breathing with the rest on SHARP_PULSE (the coast,
                 the graticule);
         reveal  a line the pulse reveals: faint at the trough, lit at the
                 peak (the country borders, the state lines);
         fill    a surface: faint face on, brighter toward the limb, in scan
                 lines - the land;
         skin    the sphere itself: almost nothing face on, a bright
                 silhouette, in scan lines - what makes the planet a volume of
                 light. */
    const sharpMat = (
      kind: "line" | "reveal" | "fill" | "skin",
      strength: number,
      back: number,
      side: THREE.Side = THREE.DoubleSide,
    ) =>
      new THREE.ShaderMaterial({
        transparent: true,
        depthWrite: false,
        side,
        blending: THREE.AdditiveBlending,
        uniforms: { ...sharpU, uStrength: { value: strength }, uBack: { value: back } },
        vertexShader: [
          "varying vec3 vW; varying float vFacing;",
          "void main() {",
          "  vW = (modelMatrix * vec4(position, 1.0)).xyz;",
          "  vec3 centre = (modelMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz;",
          "  vFacing = dot(normalize(vW - centre), normalize(cameraPosition - vW));",
          "  gl_Position = projectionMatrix * viewMatrix * vec4(vW, 1.0);",
          "}",
        ].join("\n"),
        fragmentShader: [
          "uniform vec3 uColor; uniform float uConv; uniform float uTime;",
          "uniform float uStrength; uniform float uBack;",
          "varying vec3 vW; varying float vFacing;",
          "void main() {",
          "  if (vW.y > uConv) discard;",
          "  float front = smoothstep(-0.02, 0.22, vFacing);",
          "  if (front <= 0.0 && uBack <= 0.0) discard;",
          "  float a = uStrength * mix(uBack, 1.0, front);",
          "  float scan = 0.8 + 0.2 * sin(vW.y * 240.0 - uTime * 5.0);",
          kind === "line"
            ? "  a *= " + SHARP_PULSE + ";"
            : kind === "reveal"
              ? "  a *= mix(0.16, 1.18, pow(" + SHARP_WAVE + ", 1.4));"
              : kind === "fill"
              ? "  a *= (0.25 + 0.9 * pow(1.0 - clamp(vFacing, 0.0, 1.0), 1.6)) * scan;"
              : "  a = uStrength * (0.035 + pow(1.0 - clamp(vFacing, 0.0, 1.0), 2.4)) * scan;",
          "  a *= 1.0 + 2.0 * (1.0 - smoothstep(0.0, 0.06, uConv - vW.y));",
          "  gl_FragColor = vec4(uColor * a, a);",
          "}",
        ].join("\n"),
      });
    /* The sphere's skin, a hair inside the coastlines, near side only - the
       far side's silhouette is the same ring. */
    sharpGroup.add(new THREE.Mesh(new THREE.SphereGeometry(1.012, 96, 64), sharpMat("skin", 0.85, 0, THREE.FrontSide)));
    /* The sharp layers by region, so `paint` lights a chosen continent here as
       it does the plates and the hologram's pixels: `base` is each one's
       strength at rest. */
    const sharpLands: {
      region: RegionId;
      secondary: boolean;
      mat: THREE.ShaderMaterial;
      base: number;
    }[] = [];
    /* The hex cells' region lights, by holo_hexglobe.json's region index, for
       the same easing (uRegion in the cell shader). */
    const cellRegions: { region: RegionId | null; secondary: boolean }[] = [];
    const cellLights = { value: Array.from({ length: 8 }, () => 1) };
    /** The cells: rim-lit plates (lib/holoCells), popping in just under the
     *  scan line and out just under the sharpening line, burning brighter
     *  near either; land bright, sea faint; each breathing on its own clock
     *  and now and then one flaring; the far side left out, as the hologram's
     *  land is. */
    const cellMat = new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
      uniforms: { ...sharpU, uStrength: { value: 1.35 }, uRegion: cellLights },
      vertexShader: [
        "attribute float aRim; attribute float aSeed; attribute float aRegion;",
        "uniform float uSweep; uniform float uConv; uniform float uRegion[8];",
        "varying float vRim; varying float vSeed; varying float vBurn; varying float vFacing;",
        "varying float vLand; varying float vLight;",
        "void main() {",
        "  mat4 m = modelMatrix * instanceMatrix;",
        "  vec3 c = (m * vec4(0.0, 0.0, 0.0, 1.0)).xyz;",
        "  float pop = (1.0 - smoothstep(-0.06, 0.0, c.y - uSweep)) * smoothstep(-0.06, 0.0, c.y - uConv);",
        "  vBurn = max(1.0 - smoothstep(0.0, 0.1, abs(c.y - uSweep)), 1.0 - smoothstep(0.0, 0.08, abs(c.y - uConv)));",
        "  vec3 centre = (modelMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz;",
        "  vFacing = dot(normalize(c - centre), normalize(cameraPosition - c));",
        "  vLand = step(-0.5, aRegion);",
        "  vLight = aRegion < -0.5 ? 1.0 : uRegion[int(aRegion + 0.5)];",
        "  vRim = aRim;",
        "  vSeed = aSeed;",
        "  gl_Position = projectionMatrix * viewMatrix * m * vec4(position * pop, 1.0);",
        "}",
      ].join("\n"),
      fragmentShader: [
        "uniform vec3 uColor; uniform float uTime; uniform float uStrength;",
        "varying float vRim; varying float vSeed; varying float vBurn; varying float vFacing;",
        "varying float vLand; varying float vLight;",
        "void main() {",
        "  float front = smoothstep(-0.02, 0.22, vFacing);",
        "  if (front <= 0.0) discard;",
        "  float a = uStrength * front * mix(0.3, 1.0, vLand) * vLight;",
        "  a *= mix(0.4, 1.0, smoothstep(0.5, 0.97, vRim));",
        "  a *= 0.72 + 0.28 * sin(uTime * (1.1 + 2.3 * vSeed) + vSeed * 61.0);",
        "  a *= 1.0 + 1.6 * step(0.992, fract(sin(floor(uTime * 2.0 + vSeed * 97.0) * 12.9898) * 43758.5453));",
        "  a *= 1.0 + 2.2 * vBurn;",
        "  gl_FragColor = vec4(uColor * a, a);",
        "}",
      ].join("\n"),
    });
    /* ---- ISRAEL, MAGNIFIED (the sharpening hologram only) ----
       The home country is too small to read on a planet this size: its whole
       outline is a sliver inside the home ring. So while this hologram is up
       the ring projects it, as asked (2026-09-30): a lens of light
       floats up off the planet above the ring, a cone of the ring's light
       spreading up into it, and in the lens Israel about five times over -
       its outline and its surface (holo_sharp_globe.py's sharp_isr_*), north
       up and turned to the reader however the planet is turned.

       HIDDEN UNTIL ASKED FOR. The ring is always there; the cone and the
       lens come only when Israel is chosen - by the ISRAEL chip on the left
       or by clicking the ring itself (`pick`) - and go when it is let go.
       They also wait for the planet to have sharpened, and fade as Israel
       turns away round the back. Nothing of it exists under the other
       globes. */
    const LENS_R = 0.22;
    /** Israel's height in the lens: five times its height on the planet. */
    const LENS_ISR = 0.34;
    const lensU = {
      uVis: { value: 0 },
      uGain: { value: 1 },
      uTime: holoUniforms.uTime,
      uColor: holoUniforms.uColor,
    };
    /** `kind`: the lens's glass (faint, brighter toward its edge), its rim,
     *  Israel's outline, or Israel's surface (in scan lines). All breathe on
     *  SHARP_PULSE, with the map. Drawn over everything: it floats in front. */
    const lensMat = (kind: "glass" | "rim" | "line" | "fill", strength: number) =>
      new THREE.ShaderMaterial({
        transparent: true,
        depthWrite: false,
        depthTest: false,
        side: THREE.DoubleSide,
        blending: THREE.AdditiveBlending,
        uniforms: { ...lensU, uStrength: { value: strength } },
        vertexShader: [
          "varying vec2 vP; varying vec3 vW;",
          "void main() {",
          "  vP = position.xy;",
          "  vW = (modelMatrix * vec4(position, 1.0)).xyz;",
          "  gl_Position = projectionMatrix * viewMatrix * vec4(vW, 1.0);",
          "}",
        ].join("\n"),
        fragmentShader: [
          "uniform vec3 uColor; uniform float uTime; uniform float uStrength;",
          "uniform float uVis; uniform float uGain;",
          "varying vec2 vP; varying vec3 vW;",
          "void main() {",
          "  float scan = 0.8 + 0.2 * sin(vW.y * 240.0 - uTime * 5.0);",
          "  float a = uStrength;",
          kind === "glass"
            ? "  a *= (0.05 + 0.55 * pow(clamp(length(vP) / " + LENS_R.toFixed(3) + ", 0.0, 1.0), 6.0)) * scan;"
            : kind === "fill"
              ? "  a *= scan;"
              : "",
          "  a *= uVis * uGain * " + SHARP_PULSE + ";",
          "  gl_FragColor = vec4(uColor * a, a);",
          "}",
        ].join("\n"),
      });
    const lens = new THREE.Group();
    lens.visible = false;
    scene.add(lens);
    /* A BACKING IN THE PAGE'S NAVY, drawn first: a lens of pure light let
       the map behind it through, and Israel five times over sat in a tangle
       of the Black Sea's and Turkey's lines. Like the hologram's body, it
       covers what is behind while the lens's own light goes on top - so the
       lens shows what it magnifies and nothing else. */
    const lensBackMat = new THREE.MeshBasicMaterial({
      color: 0x050b16,
      transparent: true,
      opacity: 0,
      depthWrite: false,
      depthTest: false,
      toneMapped: false,
    });
    const lensBack = new THREE.Mesh(new THREE.CircleGeometry(LENS_R, 72), lensBackMat);
    lensBack.renderOrder = 10; // after the planet and its light
    lens.add(lensBack);
    const lensGlass = new THREE.Mesh(new THREE.CircleGeometry(LENS_R, 72), lensMat("glass", 1));
    const lensRim = new THREE.Mesh(new THREE.RingGeometry(LENS_R * 0.972, LENS_R, 96), lensMat("rim", 1.1));
    lensGlass.renderOrder = lensRim.renderOrder = 11; // on the backing
    lens.add(lensGlass, lensRim);
    /** Israel in the lens: the GLB's shape is a unit tall, centred. */
    const lensIsrael = new THREE.Group();
    lensIsrael.scale.setScalar(LENS_ISR);
    lens.add(lensIsrael);
    /* The cone of light from the ring up into the lens: a flat trapezoid
       turned to the reader, rewritten each frame between the two - the ring's
       width at the planet, the lens's at the lens - bright along its edges and
       fading into the glass, a pulse of light running up it. */
    const lensBeamPos = new Float32Array(12);
    const lensBeamGeo = new THREE.BufferGeometry();
    lensBeamGeo.setAttribute("position", new THREE.BufferAttribute(lensBeamPos, 3));
    lensBeamGeo.setAttribute("uv", new THREE.Float32BufferAttribute([0, 0, 1, 0, 0, 1, 1, 1], 2));
    lensBeamGeo.setIndex([0, 1, 2, 2, 1, 3]);
    const lensBeam = new THREE.Mesh(
      lensBeamGeo,
      new THREE.ShaderMaterial({
        transparent: true,
        depthWrite: false,
        depthTest: false,
        side: THREE.DoubleSide,
        blending: THREE.AdditiveBlending,
        uniforms: { ...lensU, uStrength: { value: 0.75 } },
        vertexShader: "varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.0); }",
        fragmentShader: [
          "uniform vec3 uColor; uniform float uTime; uniform float uStrength;",
          "uniform float uVis; uniform float uGain;",
          "varying vec2 vUv;",
          "void main() {",
          "  float edge = pow(abs(vUv.x - 0.5) * 2.0, 3.0);",
          "  float along = smoothstep(0.0, 0.12, vUv.y) * (1.0 - smoothstep(0.55, 1.0, vUv.y));",
          "  float run = 1.0 + 1.4 * exp(-pow((vUv.y - fract(uTime * 0.55)) / 0.08, 2.0));",
          "  float a = uStrength * (0.12 + 0.88 * edge) * along * run;",
          "  a *= uVis * uGain * " + SHARP_PULSE + ";",
          "  gl_FragColor = vec4(uColor * a, a);",
          "}",
        ].join("\n"),
      }),
    );
    lensBeam.frustumCulled = false;
    lensBeam.visible = false;
    scene.add(lensBeam);
    /** How far the lens has come in (0..1), eased each frame. */
    let lensShow = 0;
    const lensA = new THREE.Vector3(); // the ring's centre, world
    const lensN = new THREE.Vector3(); // the planet's outward normal there
    const lensP = new THREE.Vector3(); // the lens's centre
    const lensEye = new THREE.Vector3();
    const lensSide = new THREE.Vector3();
    const lensB = new THREE.Vector3();
    /** Place the lens and its cone for this frame, or put them away. */
    function placeLens(steps: number) {
      const home = facing.get(HOME);
      let want = 0;
      if (home && sharpT > 0) {
        lensA.copy(home).multiplyScalar(1.035);
        globe.localToWorld(lensA);
        lensN.copy(lensA).normalize(); // the planet sits at the world's origin
        lensEye.copy(camera.position).sub(lensA).normalize();
        /* ONLY WHEN ASKED FOR: Israel chosen - by the ISRAEL chip or by the
           home ring itself (see `pick`). Hidden at all other times, the ring
           alone marking the country (2026-09-30). And only on a planet
           that has sharpened, with Israel on the near side - and after the
           ring it rises out of has come in (`ringHeld`). */
        want =
          (selectedRef.current === HOME ? 1 : 0) *
          (convT >= 1 && ringIn >= 1 ? 1 : 0) *
          THREE.MathUtils.smoothstep(lensN.dot(lensEye), 0.15, 0.45);
      }
      lensShow += (want - lensShow) * approach(want > lensShow ? 0.08 : 0.14, steps);
      if (lensShow < 0.004) {
        lensShow = 0;
        lens.visible = lensBeam.visible = false;
        return;
      }
      lens.visible = lensBeam.visible = true;
      // Up off the planet above the ring, a little out toward the reader,
      // and never off the top of the frame: pushed aside instead.
      lensP.copy(lensA).addScaledVector(lensN, 0.16);
      lensP.y += 0.46;
      const over = lensP.y + LENS_R - 1.02;
      if (over > 0) {
        lensP.y -= over;
        lensP.x += over;
      }
      lens.position.copy(lensP);
      lens.quaternion.copy(camera.quaternion); // turned to the reader
      const sel = selectedRef.current;
      const gain = sel === HOME || hovered === HOME ? 1.35 : sel ? 0.7 : 1;
      lensU.uGain.value += (gain - lensU.uGain.value) * approach(0.18, steps);
      lensU.uVis.value = lensShow;
      lensBackMat.opacity = 0.9 * lensShow;
      // The cone: from the ring to where the lens's rim faces it.
      lensB.set(lensA.x - lensP.x, lensA.y - lensP.y, 0);
      if (lensB.lengthSq() < 1e-8) lensB.set(0, -1, 0);
      lensB.normalize().multiplyScalar(LENS_R * 0.92).add(lensP);
      lensSide.subVectors(lensB, lensA).cross(lensEye.set(0, 0, 1)).normalize();
      const w0 = 0.087; // the ring's radius
      const w1 = LENS_R * 0.9;
      lensBeamPos.set(
        [
          lensA.x - lensSide.x * w0, lensA.y - lensSide.y * w0, lensA.z - lensSide.z * w0,
          lensA.x + lensSide.x * w0, lensA.y + lensSide.y * w0, lensA.z + lensSide.z * w0,
          lensB.x - lensSide.x * w1, lensB.y - lensSide.y * w1, lensB.z - lensSide.z * w1,
          lensB.x + lensSide.x * w1, lensB.y + lensSide.y * w1, lensB.z + lensSide.z * w1,
        ],
        0,
      );
      lensBeamGeo.attributes.position.needsUpdate = true;
    }

    /* Both files have to be in before there is anything to switch to. */
    let sharpParts = 0;
    const sharpLoaded = () => {
      sharpParts++;
      if (sharpParts !== 2 || disposed) return;
      sharpen.allow(true);
      // The hex planet becomes an egg only now there is a default to leave.
      hexGlobe.allow(true);
      toDefault(); // THE DEFAULT LOOK: the page's globe, loading in
    };
    /* Without the default the hex planet is the globe, as it always was. */
    const sharpFailed = () => {
      bootVeil = false;
      ringHeld = false;
    };
    fetch(hexGlobeUrl)
      .then((r) => r.json() as Promise<{ regions: string[]; radius: number; stride: number; count: number; data: number[] }>)
      .then((doc) => {
        if (disposed) return;
        doc.regions.forEach((name) => {
          const region = regionFromMesh("Globe_" + name);
          cellRegions.push({ region, secondary: !!region && name !== region });
        });
        const n = doc.count;
        const geo = hexPlate();
        const seed = new Float32Array(n);
        const reg = new Float32Array(n);
        const mesh = new THREE.InstancedMesh(geo, cellMat, n);
        const m4 = new THREE.Matrix4();
        const c = new THREE.Vector3();
        const t = new THREE.Vector3();
        const b = new THREE.Vector3();
        const s = new THREE.Vector3();
        for (let i = 0; i < n; i++) {
          const o = i * doc.stride;
          const d = doc.data;
          c.set(d[o], d[o + 1], d[o + 2]).normalize(); // the cell's normal, too
          t.set(d[o + 3], d[o + 4], d[o + 5]).normalize();
          b.crossVectors(t, c);
          m4.makeBasis(b, t, c).scale(s.setScalar(d[o + 6])).setPosition(c.multiplyScalar(doc.radius));
          mesh.setMatrixAt(i, m4);
          const h = Math.sin(i * 127.1 + 311.7) * 43758.5453;
          seed[i] = h - Math.floor(h);
          reg[i] = d[o + 7];
        }
        geo.setAttribute("aSeed", new THREE.InstancedBufferAttribute(seed, 1));
        geo.setAttribute("aRegion", new THREE.InstancedBufferAttribute(reg, 1));
        mesh.frustumCulled = false;
        sharpGroup.add(mesh);
        sharpLoaded();
      })
      .catch(() => {
        /* No cells, no third egg: its glyph never appears. */
        sharpFailed();
      });
    const sharpLoader = new GLTFLoader();
    sharpLoader.setMeshoptDecoder(MeshoptDecoder);
    sharpLoader.load(sharpUrl, (gltf) => {
      if (disposed) return;
      /* Israel magnified is the lens's, not the planet's: taken out first,
         so the traverse below never sees it. */
      for (const name of ["sharp_isr_fill", "sharp_isr_outline"]) {
        const o = gltf.scene.getObjectByName(name);
        if (!(o instanceof THREE.Mesh)) continue;
        o.removeFromParent();
        o.position.set(0, 0, 0);
        o.material = name === "sharp_isr_fill" ? lensMat("fill", 0.55) : lensMat("line", 1.5);
        o.renderOrder = 12; // on the lens's glass
        lensIsrael.add(o);
      }
      gltf.scene.traverse((o) => {
        if (!(o instanceof THREE.Mesh)) return;
        const land = (prefix: string, base: number, mat: THREE.ShaderMaterial) => {
          const key = o.name.slice(prefix.length);
          const region = regionFromMesh("Globe_" + key);
          if (region) sharpLands.push({ region, secondary: key !== region, mat, base });
          o.material = mat;
        };
        /* Israel's coast is its whole outline (holo_sharp_globe.py, ISRAEL IS
           DRAWN FROM ITS OWN OUTLINE), and a quarter brighter than a coast:
           the home country, all of it lit, not two strokes of it. */
        if (o.name === "sharp_coast_Israel") land("sharp_coast_", SHARP_COAST * 1.25, sharpMat("line", SHARP_COAST * 1.25, 0));
        else if (o.name.startsWith("sharp_coast_")) land("sharp_coast_", SHARP_COAST, sharpMat("line", SHARP_COAST, 0));
        else if (o.name.startsWith("sharp_fill_")) land("sharp_fill_", 0.85, sharpMat("fill", 0.85, 0));
        // the pulse reveals the borders between countries and, finer, the
        // lines between states and provinces
        else if (o.name === "sharp_border") o.material = sharpMat("reveal", 0.72, 0);
        else if (o.name === "sharp_states") o.material = sharpMat("reveal", 0.6, 0);
        /* The graticule: the one layer that runs round the back, as the
           hologram's grid does, and for the same reason. */
        else o.material = sharpMat("line", 0.42, 0.8);
      });
      sharpGroup.add(gltf.scene);
      sharpLoaded();
    }, undefined, sharpFailed);

    /* ---- The pointer's interference, while the sharpening hologram is up ----
       The landing hologram's (lib/holoTear), torn on the finished frame. */
    const tear = holoTear(renderer, new THREE.Color(HOLO));
    const tearPtr = { x: 0, y: 0, on: false };
    const tearC = new THREE.Vector3(); // the planet's centre, projected
    const tearE = new THREE.Vector3(); // a point on its edge, projected
    const onTearMove = (e: PointerEvent) => {
      const r = el.getBoundingClientRect();
      tearPtr.x = e.clientX - r.left;
      tearPtr.y = e.clientY - r.top;
      tearPtr.on = e.pointerType !== "touch";
    };
    const onTearLeave = () => {
      tearPtr.on = false;
    };
    el.addEventListener("pointermove", onTearMove);
    el.addEventListener("pointerleave", onTearLeave);

    /** The meshes each region owns. A LIST, not one mesh: the Middle East is
     *  drawn separately but answers to Asia, so selecting Asia has to light two
     *  meshes and a raycast onto either has to resolve to the same region. */
    const lands = new Map<RegionId, THREE.Mesh[]>();
    /** The mesh actually named after the region. Framing is measured from this
     *  one alone - averaging Asia together with the Middle East would drag the
     *  point the globe turns to some way west of Asia. */
    const primary = new Map<RegionId, THREE.Mesh>();
    /** Meshes drawn under another region's name. */
    const secondary = new Set<THREE.Mesh>();
    const facing = new Map<RegionId, THREE.Vector3>();
    const pickable: THREE.Mesh[] = [];

    let disposed = false;
    let raf = 0;
    let ring: THREE.Mesh | null = null;
    /** The ocean shell, kept because the cloud is sampled off it. */
    let sea: THREE.Mesh | null = null;

    /* The cloud, as flat arrays rather than objects: six thousand of anything
       with a `.x` is six thousand allocations the collector has to walk. */
    let points: THREE.Points | null = null;
    let fieldGeo: THREE.BufferGeometry | null = null;
    let rest: Float32Array | null = null;
    let pos: Float32Array | null = null;
    let vel: Float32Array | null = null;
    /** A fixed axis per mote. THE CURL IS A CROSS PRODUCT WITH THIS, not a sum
     *  of sines: three trig calls times six thousand motes is eighteen thousand
     *  a frame, and this reads the same for about nine flops. */
    let swirl: Float32Array | null = null;
    let spd: Float32Array | null = null;
    let N = 0;

    /* ONE SET OF UNIFORM OBJECTS, SHARED BY REFERENCE. Every land mesh gets its
       own material below - eight of them, plus the sea - and each one's shader
       is handed these same three objects, so a single write per frame moves all
       nine craters together. Copies would need nine writes and would drift. */
    const craterUniforms = {
      uCraterDir: { value: new THREE.Vector3(0, 0, 1) },
      uCraterRadius: { value: CRATER_W },
      uCraterDepth: { value: 0 },
      /** How open the wound is, 0..1. Separate from the depth because the
       *  shading wants a share, not a distance. */
      uCraterShade: { value: 0 },
      /** What is left of the crust's own light at the bottom of the hole. Not
       *  zero: a floor that goes black stops reading as the same planet, and
       *  the dust needs something to sit against rather than a void. */
      uCraterFloor: { value: 0.2 },
      /** The cage inside. Holo, so the interior belongs to the same instrument
       *  as the glyph that opens it. */
      uLattice: { value: new THREE.Color(HOLO) },
    };

    /** Splice a chunk into a stock shader, complaining in development if the
     *  seam it was looking for has moved.
     *
     *  A `replace` that matches nothing returns the string unchanged, so a
     *  renamed include in some future three would leave the crater compiling
     *  perfectly and doing nothing - the same silent failure as displacing
     *  along a normal that is not there, and just as hard to see. */
    function splice(src: string, find: string, add: string): string {
      const out = src.replace(find, find + "\n" + add);
      if (import.meta.env.DEV && out === src) {
        console.warn("[globe] crater: no seam at " + find);
      }
      return out;
    }

    /** Teach a stock MeshStandardMaterial to dent.
     *
     *  `onBeforeCompile` rather than a hand-written ShaderMaterial, and the
     *  reason is `paint()` below: it eases `emissiveIntensity` on these
     *  materials every frame, and that is what carries hover and selection. A
     *  replacement material has no such property, so swapping one in would keep
     *  the crater and quietly kill the continent lighting. This way the whole
     *  PBR rig, the lights, the tone mapping and the flat shading are untouched
     *  and the look at rest is the look that shipped. */
    function craterize(mat: THREE.MeshStandardMaterial, kind: "crust" | "core") {
      mat.onBeforeCompile = (shader) => {
        Object.assign(shader.uniforms, craterUniforms);

        if (kind === "crust") {
          /* Land and ocean tiles alike: dented per vertex into a bowl, with the
             floor shadow on the fragment side for depth. */
          let v = splice(shader.vertexShader, "#include <common>", CRATER_DECL);
          v = splice(
            v,
            "#include <begin_vertex>",
            CRUST_FALLOFF + "\n" + CRATER_PUSH,
          );
          shader.vertexShader = v;

          let f = splice(
            shader.fragmentShader,
            "#include <common>",
            CRATER_DECL_FRAG,
          );
          f = splice(f, "#include <emissivemap_fragment>", CRATER_SHADE);
          shader.fragmentShader = f;
          return;
        }

        let v = splice(shader.vertexShader, "#include <common>", CORE_DECL);

        if (kind === "core") {
          /* THE SEA IS THE ONLY HALF THAT NEEDS ITS NORMALS TOUCHED, which is
             the real reason there are two variants.

             The land is flat-shaded, and three derives flat normals in the
             fragment stage from the derivatives of the displaced view position
             - so moving the vertices relights every facet exactly, for free,
             and any normal code here would be dead. The sea is smooth and
             carries real normals from computeVertexNormals, so without this its
             crater floor would go on being lit as though it were still a
             sphere.

             The perturbed normal is analytic rather than sampled: for a purely
             radial displacement of a sphere the surface is r(s) = r - D*w(s),
             and its normal follows from w's own slope. `mix` on a `step` keeps
             the original normal EXACTLY while the crater is shut, so the globe
             at rest is untouched rather than merely indistinguishable. */
          v = splice(
            v,
            "#include <beginnormal_vertex>",
            [
              CORE_FALLOFF,
              "  float craterR  = length(position);",
              "  float craterDW = 6.0 * craterT * (1.0 - craterT) / uCraterRadius;",
              "  vec3  craterN  = normalize((craterR - uCraterDepth * craterWgt) * craterOut",
              "                 + uCraterDepth * craterDW * (uCraterDir - craterS * craterOut));",
              "  objectNormal = mix(objectNormal, craterN, step(1e-5, uCraterDepth));",
            ].join("\n"),
          );
          v = splice(v, "#include <begin_vertex>", CRATER_PUSH);
        }

        shader.vertexShader = v;

        /* The core does not take the floor shadow. It is the thing being
           revealed rather than part of the crust, so it gains light inside the
           wound instead of losing it. */
        let f = splice(
          shader.fragmentShader,
          "#include <common>",
          CORE_DECL_FRAG,
        );
        f = splice(f, "#include <emissivemap_fragment>", CORE_LATTICE);
        shader.fragmentShader = f;
      };
      /* A CONSTANT KEY, NOT A UNIQUE ONE. three's program cache key does not
         include anything onBeforeCompile does, so the eight land materials
         already share one compiled program; two constants keep it that way.
         Keying per mesh would compile the same shader eight times. */
      mat.customProgramCacheKey = () => "crater-" + kind;
    }

    new GLTFLoader().load(globeUrl, (gltf) => {
      if (disposed) return;
      gltf.scene.traverse((o) => {
        if (!(o instanceof THREE.Mesh)) return;
        /* The baked sea mask arrives as TEXCOORD_0, which three names `uv`, and
           only the core carries one. Copied to a private name rather than read
           as `uv`, because MeshStandardMaterial only DECLARES `attribute vec2
           uv` when a map is present - so referencing it directly would either
           be undeclared here or collide with three's own declaration the day
           someone adds a texture. Same buffer, no extra memory. */
        const region = regionFromMesh(o.name);
        if (region) {
          const mat = new THREE.MeshStandardMaterial({
            color: 0x0a3766,
            emissive: HOLO,
            emissiveIntensity: EMIT.REST,
            roughness: 0.42,
            metalness: 0.1,
            // The plates are faceted, and the GLB ships without normals - which
            // is what let its vertices merge. Flat shading is what that means.
            flatShading: true,
          });
          craterize(mat, "crust");
          mat.clippingPlanes = [hexClip]; // THE HOLOGRAM's scan line
          o.material = mat;
          const list = lands.get(region);
          if (list) list.push(o);
          else lands.set(region, [o]);
          if (o.name === "Globe_" + region) primary.set(region, o);
          else secondary.add(o);
          pickable.push(o);
        } else if (o.name === "Globe_Core") {
          /* THE CORE IS WHAT MAKES THE OCEAN READ AS PLATES, and it is the only
             job it has. The ocean's tiles are flat polygons at exactly radius 1
             with no thickness at all, inset from each other - so what the eye
             reads as a gap between two plates is this sphere, 0.015 further
             down, seen through the hole.

             WHICH MEANS IT HAS TO BE MARKEDLY DARKER THAN THE OCEAN. The first
             pass gave both meshes the same material, and the result was a flat
             navy field with no tiling visible anywhere: a plate and the gap
             behind it were being painted the same colour, so there was nothing
             to see through to. The contrast between these two materials IS the
             plating. */
          o.geometry.computeVertexNormals(); // closed and shared: genuinely smooth
          const mat = new THREE.MeshStandardMaterial({
            color: 0x02060d,
            emissive: 0x04121f,
            emissiveIntensity: 0.35,
            roughness: 0.95,
            metalness: 0.0,
          });
          craterize(mat, "core");
          mat.clippingPlanes = [hexClip]; // THE HOLOGRAM's scan line
          o.material = mat;
        } else {
          /* The ocean: 1,911 flat tiles laid on the sphere, which is the look
             this globe was rebuilt around.

             NOT SMOOTHED. `computeVertexNormals` on coplanar zero-thickness
             tiles hands every one of them the same normal, and the whole ocean
             goes evenly lit and featureless - which is half of why the first
             attempt at this looked like a painted sphere. Flat shading, the
             same as the land, so each tile catches the light on its own. */
          const mat = new THREE.MeshStandardMaterial({
            color: 0x0a2b4a,
            emissive: 0x0a2b4a,
            emissiveIntensity: 0.32,
            roughness: 0.8,
            metalness: 0.0,
            flatShading: true,
          });
          /* THE OCEAN HAS TO DENT TOO, and it is not decoration. The land
             plates sit ON this shell rather than replacing it, so denting only
             the land would drive it straight through and the hole would show
             ocean. Nothing beneath would ever be visible. */
          craterize(mat, "crust");
          mat.clippingPlanes = [hexClip]; // THE HOLOGRAM's scan line
          o.material = mat;
          /* THE CLOUD IS SAMPLED OFF THE OCEAN, which is what makes the motes
             water rather than decoration. This mesh is the sea and only the
             sea - not one of its 1,911 tiles lies within ten degrees of any
             continent's centre - so sampling it puts drifting particles under
             water and nowhere else, with no mask, no threshold and no guess at
             where a coastline runs. */
          sea = o;
        }
      });
      globe.add(gltf.scene);

      /* Where each continent sits, as a direction in the GLOBE's own space.
         This export carries no node transforms - the exporter baked the Y-up
         conversion into the vertex data - so today local and globe space are
         the same and the round trip through world is an identity. It is kept
         because that is a property of how the .blend happens to be exported
         rather than something this file can rely on: re-export with the
         hierarchy intact and the naive version would silently point at the
         wrong part of a differently-oriented planet.

         The bounding sphere is the right centre to use - it is the middle of
         the plates that actually exist, not of the polygon that cut them. */
      globe.updateMatrixWorld(true);
      for (const [region, mesh] of primary) {
        mesh.geometry.computeBoundingSphere();
        const c = mesh.geometry.boundingSphere?.center.clone();
        if (!c) continue;
        mesh.localToWorld(c);
        globe.worldToLocal(c);
        facing.set(region, c.normalize());
      }
      /* A ring on the home country, because two hexagons are findable only if
         you already know where to look. Laid flat against the sphere so it
         reads as an annotation on the map rather than an object floating above
         it, and depth-tested so it disappears with Israel round the back. */
      const home = facing.get(HOME);
      if (home) {
        ring = new THREE.Mesh(
          new THREE.RingGeometry(0.075, 0.087, 64),
          new THREE.MeshBasicMaterial({
            color: HOLO,
            transparent: true,
            opacity: 0.5,
            side: THREE.DoubleSide,
            depthWrite: false,
            blending: THREE.AdditiveBlending,
          }),
        );
        ring.position.copy(home).multiplyScalar(1.035);
        ring.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), home);
        globe.add(ring);
      }

      buildField();
      onReadyRef.current?.();
    });

    /** Scatter the cloud once, over the ocean shell.
     *
     *  OFF THE SEA RATHER THAN THE LAND, and that is the whole of the choice.
     *  The sea is a closed sphere that covers the globe - the plates sit on it
     *  rather than replacing it - so one sampler gives even coverage
     *  everywhere, including under the continents. The land is a set of
     *  extruded prisms, and sampling those spreads motes down the side walls
     *  and under the overhangs, which comes out lumpy.
     *
     *  Pulled in along the radius rather than along the sampled normal. Either
     *  works here, but the radius is the direction the crust moves in, so the
     *  inset and the crater depth are then in the same units and the note on
     *  FIELD_INSET is a comparison rather than an approximation. */
    function buildField() {
      if (!sea) return;
      const coarse = window.matchMedia("(pointer: coarse)").matches;
      /* Chromium only, and absent on iOS - so the coarse test has to come
         first, or an iPhone with no `deviceMemory` falls through to the full
         count. */
      const mem = (navigator as Navigator & { deviceMemory?: number })
        .deviceMemory;
      N = coarse || (typeof mem === "number" && mem <= 4)
        ? FIELD_N_LIGHT
        : FIELD_N;

      const rand = mulberry32(0x6c08e);
      const sampler = new MeshSurfaceSampler(sea);
      /* THE TYPES LAG THE RUNTIME HERE, and the version numbers do not show it:
         @types/three 0.185.4 matches three 0.185.1, but it still describes an
         older MeshSurfaceSampler - it declares `binarySearch` and `sampleFace`,
         which the shipped code has renamed to private `_binarySearch` and
         `_sampleFace`, and it omits `setRandomGenerator` and `randomFunction`
         altogether. The method is there; only the declaration is missing.

         Narrowed to the one method rather than casting the sampler to `any`,
         and optional so that a three which really did drop it would cost the
         cloud its determinism rather than take the page down. */
      (sampler as unknown as {
        setRandomGenerator?: (f: () => number) => unknown;
      }).setRandomGenerator?.(rand);
      sampler.build();

      rest = new Float32Array(N * 3);
      pos = new Float32Array(N * 3);
      vel = new Float32Array(N * 3);
      swirl = new Float32Array(N * 3);
      spd = new Float32Array(N);

      const p = new THREE.Vector3();
      for (let i = 0; i < N; i++) {
        sampler.sample(p);
        p.normalize().multiplyScalar(1 - FIELD_INSET);
        const o = i * 3;
        rest[o] = pos[o] = p.x;
        rest[o + 1] = pos[o + 1] = p.y;
        rest[o + 2] = pos[o + 2] = p.z;
        // Any axis will do, so long as it is the same one every frame.
        const a = rand() * Math.PI * 2;
        const z = rand() * 2 - 1;
        const r = Math.sqrt(1 - z * z);
        swirl[o] = Math.cos(a) * r;
        swirl[o + 1] = Math.sin(a) * r;
        swirl[o + 2] = z;
      }

      fieldGeo = new THREE.BufferGeometry();
      const posAttr = new THREE.BufferAttribute(pos, 3);
      posAttr.setUsage(THREE.DynamicDrawUsage);
      const spdAttr = new THREE.BufferAttribute(spd, 1);
      spdAttr.setUsage(THREE.DynamicDrawUsage);
      fieldGeo.setAttribute("position", posAttr);
      fieldGeo.setAttribute("aSpeed", spdAttr);
      /* The cloud is inside a sphere it never leaves, and three would otherwise
         recompute a bounding sphere from six thousand points on every frame the
         buffer changes. */
      fieldGeo.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 1);

      const fieldMat = new THREE.ShaderMaterial({
        vertexShader: FIELD_VERT,
        fragmentShader: FIELD_FRAG,
        transparent: true,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
        /* DEPTH TEST STAYS ON, and it is doing the real work. The crust is
           opaque at radius 1 and the cloud rests at 0.92, so everywhere outside
           the crater the shell simply rejects it; inside, the floor has sunk to
           0.78 and it comes through. Turn this off and the dust draws over the
           whole planet. */
        depthTest: true,
        uniforms: {
          uCraterDir: craterUniforms.uCraterDir,
          uCraterRadius: craterUniforms.uCraterRadius,
          uPixelRatio: { value: renderer.getPixelRatio() },
          uCold: { value: new THREE.Color(HOLO) },
          uHot: { value: new THREE.Color(0xffffff) },
        },
      });

      points = new THREE.Points(fieldGeo, fieldMat);
      points.visible = false;
      // Into the group, so the cloud turns with the planet it is inside.
      globe.add(points);
    }

    /** One step of the cloud. Reads and writes the flat arrays in place. */
    function stepField(steps: number) {
      if (!pos || !vel || !rest || !swirl || !spd || !fieldGeo) return;
      const damp = Math.pow(FIELD_DAMP, steps);
      const k = FIELD_SPRING * steps;
      const curl = FIELD_CURL * steps;
      for (let i = 0; i < N; i++) {
        const o = i * 3;
        const px = pos[o];
        const py = pos[o + 1];
        const pz = pos[o + 2];
        let vx = vel[o];
        let vy = vel[o + 1];
        let vz = vel[o + 2];

        vx += (rest[o] - px) * k;
        vy += (rest[o + 1] - py) * k;
        vz += (rest[o + 2] - pz) * k;

        vx += (py * swirl[o + 2] - pz * swirl[o + 1]) * curl;
        vy += (pz * swirl[o] - px * swirl[o + 2]) * curl;
        vz += (px * swirl[o + 1] - py * swirl[o]) * curl;

        vx *= damp;
        vy *= damp;
        vz *= damp;
        vel[o] = vx;
        vel[o + 1] = vy;
        vel[o + 2] = vz;

        pos[o] = px + vx * steps;
        pos[o + 1] = py + vy * steps;
        pos[o + 2] = pz + vz * steps;

        const sp = Math.sqrt(vx * vx + vy * vy + vz * vz) * FIELD_SPEED;
        spd[i] = sp > 1 ? 1 : sp;
      }
      fieldGeo.attributes.position.needsUpdate = true;
      fieldGeo.attributes.aSpeed.needsUpdate = true;
    }

    // ---- turning -----------------------------------------------------------
    let yaw = -1.15; // opens on the Atlantic: the Americas and Europe at once
    let pitch = PITCH_REST;
    let vYaw = 0;
    let vPitch = 0;
    /** Set while easing to a chosen continent; inertia is suspended until the
     *  globe arrives, or the ease fights the throw. */
    let target: { yaw: number; pitch: number } | null = null;

    let dragging = false;
    let lastX = 0;
    let lastY = 0;
    let travel = 0;
    let hovered: RegionId | null = null;
    /* Every finger currently on the canvas, and which one leads. The first
       finger down keeps that job for the whole gesture: the turn reads its
       movement alone, so a second landing cannot hand the rotation over
       mid-drag and swing the globe by the gap between two fingers. */
    const touches = new Map<number, { x: number; y: number }>();
    let primaryTouch: number | null = null;
    /** Whether a drag currently turns the planet.
     *
     *  A CURSOR ALWAYS TURNS IT. Hovering is what opens the crust, so the
     *  button never belonged to the egg - see the note in `onDown`.
     *
     *  A FINGER DEPENDS ON THE EGG. With it off, one finger turns the globe as
     *  it always has. With it on, one finger IS the crust - a touchscreen has
     *  no hover to open it with, so the drag has to be the light - and turning
     *  moves to two fingers. */
    const spins = (e: PointerEvent) =>
      e.pointerType !== "touch" || !crater.get() || touches.size >= 2;

    const ndc = new THREE.Vector2();
    const ray = new THREE.Raycaster();

    /* ---- WHERE THE READER IS PRESSING ----
       A ray against a plain unit sphere in the globe's own space, which is a
       different question from the one `pick` asks and has to stay separate.

       NOT A RAYCAST ONTO THE MESHES. Three things go wrong with that: the
       pickable list is land only, so the hole would die over every ocean; the
       hit vanishes when the pointer is over the crater it just made, so the
       hole would chase itself and flicker; and three raycasts CPU-side against
       the undisplaced buffer, so the surface it reports is not the surface on
       screen anyway. A sphere is also one quadratic instead of a walk over
       fifty-eight thousand triangles per pointermove. */
    const UNIT = new THREE.Sphere(new THREE.Vector3(0, 0, 0), 1);
    const ORIGIN = new THREE.Vector3();
    const localRay = new THREE.Ray();
    const invGlobe = new THREE.Matrix4();
    const hitPoint = new THREE.Vector3();
    /** Where the wound wants to be. Eased toward in `frame`, never snapped. */
    const wantDir = new THREE.Vector3(0, 0, 1);
    /** Whether the cursor is currently ON the planet, which is the whole of
     *  what opens the crust. Not whether a button is held: see `onDown`.
     *
     *  NOT CALLED `over`. `onMove` already binds that name to the region under
     *  the cursor, and a second `over` at this scope is shadowed by it - which
     *  compiles as a temporal-dead-zone assignment and throws on the first
     *  pointer move, taking hover, picking and the drag down together. */
    let onPlanet = false;
    let depth = 0;
    /** Net frames over budget while the wound has been open, and whether the
     *  cloud has already been thinned once. */
    let slow = 0;
    let trimmed = false;
    /** A development override, so the crater can be opened at a known bearing
     *  with no pointer at all. `null` hands control back to the pointer. */
    let force: number | null = null;

    /** Point the wound at the cursor, and say whether the cursor is actually on
     *  the planet - which is what decides whether there is a wound at all. */
    function aim(e: PointerEvent): boolean {
      const r = el.getBoundingClientRect();
      ndc.x = ((e.clientX - r.left) / r.width) * 2 - 1;
      ndc.y = -((e.clientY - r.top) / r.height) * 2 + 1;
      ray.setFromCamera(ndc, camera);
      /* Into the group's space explicitly. Local and globe space happen to be
         the same on this export, and the note by `facing` above says why that
         must not be leaned on. */
      localRay
        .copy(ray.ray)
        .applyMatrix4(invGlobe.copy(globe.matrixWorld).invert());
      const onPlanet = localRay.intersectSphere(UNIT, hitPoint) !== null;
      if (!onPlanet) {
        /* Past the limb: take the nearest point on the ray instead, so the hole
           slides round the edge rather than sticking where it last landed. The
           crust does not yield out here, but the bearing stays live, so coming
           back onto the planet opens where the cursor already is. */
        localRay.closestPointToPoint(ORIGIN, hitPoint);
      }
      if (hitPoint.lengthSq() > 1e-8) wantDir.copy(hitPoint).normalize();
      return onPlanet;
    }

    function pick(e: PointerEvent): RegionId | null {
      const r = el.getBoundingClientRect();
      ndc.x = ((e.clientX - r.left) / r.width) * 2 - 1;
      ndc.y = -((e.clientY - r.top) / r.height) * 2 + 1;
      ray.setFromCamera(ndc, camera);
      /* ON THE SHARPENING HOLOGRAM THE HOME RING IS A BUTTON: anywhere inside
         it is Israel - the second of the lens's two triggers, beside the
         ISRAEL chip (2026-09-30). Israel's own plates are two
         hexagons, too small to aim at, and inside the ring the Middle East's
         outnumber them. Under the other globes the ring is what it was. And
         a ring that has not come in yet is no button. */
      if (sharpT > 0 && ringIn > 0 && ringHit()) return HOME;
      const hit = ray.intersectObjects(pickable, false)[0];
      if (!hit) return null;
      return regionFromMesh((hit.object as THREE.Mesh).name);
    }

    /** Whether `ray` (already cast) meets the planet inside the home ring:
     *  the sphere the ring lies on, in the globe's own space, and the angle
     *  from the ring's centre within its outer edge. */
    const ringSphere = new THREE.Sphere(new THREE.Vector3(), 1.035);
    const ringRay = new THREE.Ray();
    const ringInv = new THREE.Matrix4();
    const ringAt = new THREE.Vector3();
    function ringHit() {
      const home = facing.get(HOME);
      if (!home) return false;
      ringRay.copy(ray.ray).applyMatrix4(ringInv.copy(globe.matrixWorld).invert());
      if (!ringRay.intersectSphere(ringSphere, ringAt)) return false;
      return ringAt.normalize().angleTo(home) < 0.087 / 1.035;
    }

    /** The yaw and pitch that bring a direction round to face the camera.
     *  Closed form rather than a search: with rotation order YXZ the pitch that
     *  puts the point on the equator is atan2(y, z), and the yaw that then
     *  swings it to the front follows from what is left. */
    function anglesFor(d: THREE.Vector3) {
      /* The world vector is Rx(pitch) * Ry(yaw) * d, so yaw is solved first:
         spin until the continent's meridian faces the camera, which zeroes x
         and leaves z positive. What remains is its latitude, and that is the
         tilt - so pitch never exceeds 90 degrees for any point on Earth, and
         the globe only ever leans by as much as the continent is far north. */
      const yaw = Math.atan2(-d.x, d.z);
      const pitch = Math.atan2(d.y, Math.hypot(d.x, d.z));
      return { yaw, pitch: THREE.MathUtils.clamp(pitch, -PITCH_LIMIT, PITCH_LIMIT) };
    }

    /* Handed up so the `selected` prop can drive the same motion a click does,
       which keeps the panel and the globe from disagreeing about what is
       chosen. */
    faceRegion.current = (id) => {
      if (!id) {
        target = null;
        return;
      }
      const d = facing.get(id);
      if (!d) return;
      const want = anglesFor(d);
      // Take the short way round rather than unwinding several turns.
      const turns = Math.round((yaw - want.yaw) / (Math.PI * 2));
      target = { yaw: want.yaw + turns * Math.PI * 2, pitch: want.pitch };
      vYaw = 0;
      vPitch = 0;
    };

    /** How lit a region should be: chosen, hovered, standing down for another
     *  region, or at rest. Shared by the hex plates and the hologram. */
    function wantFor(id: RegionId, sel: RegionId | null) {
      const home = id === HOME;
      return sel === id
        ? EMIT.SELECTED
        : hovered === id
          ? EMIT.HOVER
          : sel
            ? home
              ? HOME_EMIT.DIM // the home country never goes all the way out
              : EMIT.DIM // something else is chosen: stand down
            : home
              ? HOME_EMIT.REST
              : EMIT.REST;
    }

    function paint(ease: number) {
      const sel = selectedRef.current;
      /* The hologram's continents, by the plates' own rule (HOLO_LAND). Only
         while it is up; hidden, there is nothing to ease. */
      if (holoT > 0) {
        for (const h of holoLands) {
          const ratio = wantFor(h.region, sel) / EMIT.REST;
          const k = h.secondary ? ratio * SECONDARY : ratio;
          const target = HOLO_LAND * Math.pow(k, HOLO_RESPONSE);
          const u = h.mat.uniforms.uStrength;
          u.value += (target - u.value) * ease;
        }
      }
      /* The sharpening hologram's continents - coast and land surface, and
         the hex cells' region lights - by the same rule. Only while it is up. */
      if (sharpT > 0) {
        for (const h of sharpLands) {
          const ratio = wantFor(h.region, sel) / EMIT.REST;
          const k = h.secondary ? ratio * SECONDARY : ratio;
          const target = h.base * Math.pow(k, HOLO_RESPONSE);
          const u = h.mat.uniforms.uStrength;
          u.value += (target - u.value) * ease;
        }
        cellRegions.forEach((r, i) => {
          if (!r.region) return;
          const ratio = wantFor(r.region, sel) / EMIT.REST;
          const k = r.secondary ? ratio * SECONDARY : ratio;
          const lights = cellLights.value;
          lights[i] += (Math.pow(k, HOLO_RESPONSE) - lights[i]) * ease;
        });
      }
      for (const [id, meshes] of lands) {
        const want = wantFor(id, sel);
        for (const mesh of meshes) {
          const m = mesh.material as THREE.MeshStandardMaterial;
          const target = secondary.has(mesh) ? want * SECONDARY : want;
          // Eased rather than set, so a region lights up over a moment.
          m.emissiveIntensity += (target - m.emissiveIntensity) * ease;
        }
      }
      if (ring) {
        const lit = sel === HOME || hovered === HOME;
        ringLit += ((lit ? 0.95 : 0.42) - ringLit) * ease;
        // scaled by its coming in, last on the page's first globe
        (ring.material as THREE.MeshBasicMaterial).opacity = ringLit * THREE.MathUtils.smoothstep(ringIn, 0, 1);
      }
    }

    const onDown = (e: PointerEvent) => {
      /* THE BUTTON DELIBERATELY DOES NOTHING TO THE CRATER. Pressing and
         dragging are one gesture on this canvas, and an earlier version opened
         the crust on pointerdown - which meant the egg quietly took the left
         button away from spinning the globe. Hovering opens it instead, so the
         drag is left doing the only thing it has ever done. */
      dragging = true;
      travel = 0;
      if (e.pointerType === "touch") {
        touches.set(e.pointerId, { x: e.clientX, y: e.clientY });
        if (primaryTouch === null) primaryTouch = e.pointerId;
        /* ANCHOR ON THE FIRST FINGER, NOT ON THIS ONE. A second finger landing
           is the signal to start turning, and measuring the next move from
           where IT touched down would make the globe jump by the whole span
           between the two. */
        const lead = touches.get(primaryTouch);
        lastX = lead ? lead.x : e.clientX;
        lastY = lead ? lead.y : e.clientY;
      } else {
        lastX = e.clientX;
        lastY = e.clientY;
      }
      target = null;
      el.setPointerCapture(e.pointerId);
      el.style.cursor = "grabbing";
    };

    const onMove = (e: PointerEvent) => {
      if (e.pointerType === "touch") {
        if (touches.has(e.pointerId)) {
          touches.set(e.pointerId, { x: e.clientX, y: e.clientY });
        }
        /* A second finger says "turn"; it does not point at anything. Letting
           it through would aim the crust at whichever finger moved last and
           make the hole flick between the two. */
        if (primaryTouch !== null && e.pointerId !== primaryTouch) return;
      }
      /* Before the drag branch, which returns: the hole has to keep up with a
         cursor that is currently spinning the globe as well as with one that is
         only passing over it. */
      onPlanet = crater.get() ? aim(e) : false;
      if (dragging) {
        const dx = e.clientX - lastX;
        const dy = e.clientY - lastY;
        lastX = e.clientX;
        lastY = e.clientY;
        travel += Math.abs(dx) + Math.abs(dy);
        /* Travel is counted either way, so a finger that opened the crust and
           wandered is still a drag rather than a tap on whatever is underneath
           it when it lifts. */
        if (spins(e)) {
          yaw += dx * 0.0062;
          pitch = THREE.MathUtils.clamp(
            pitch + dy * 0.0045,
            -PITCH_LIMIT,
            PITCH_LIMIT,
          );
          // Velocity is the last movement, smoothed - a raw delta makes the
          // throw depend on whether the mouse happened to jump on the final
          // frame.
          vYaw = vYaw * 0.55 + dx * 0.0062 * 0.45;
          vPitch = vPitch * 0.55 + dy * 0.0045 * 0.45;
        }
        return;
      }
      const over = pick(e);
      if (over !== hovered) {
        hovered = over;
        onHoverRef.current?.(over);
        el.style.cursor = over ? "pointer" : "grab";
      }
    };

    const onUp = (e: PointerEvent) => {
      if (e.pointerType === "touch") {
        touches.delete(e.pointerId);
        if (primaryTouch === e.pointerId) primaryTouch = null;
        if (el.hasPointerCapture(e.pointerId)) {
          el.releasePointerCapture(e.pointerId);
        }
        /* ONE OF TWO FINGERS LIFTING DOES NOT END THE GESTURE - it just means
           the turn is over and whatever is left carries on. The anchor moves to
           the finger still down, or the next move would be measured from the
           one that has gone. */
        if (touches.size > 0) {
          /* NOT `rest`: this effect already binds that name to the particle
             field's rest pose (see `let rest` above), and a second one here
             would leave the word meaning two unrelated things in one closure -
             the trap the note on `over` in `aim` was written about. */
          const stillDown = [...touches.keys()][0];
          primaryTouch = primaryTouch ?? stillDown;
          const lead = touches.get(primaryTouch);
          if (lead) {
            lastX = lead.x;
            lastY = lead.y;
          }
          return;
        }
        /* The last finger is up, so the crust closes. A finger does not hover,
           so `pointerleave` never arrives to do this for us and the hole would
           be left standing open where the reader last touched. */
        onPlanet = false;
      }
      if (!dragging) return;
      dragging = false;
      if (el.hasPointerCapture(e.pointerId)) el.releasePointerCapture(e.pointerId);
      el.style.cursor = hovered ? "pointer" : "grab";
      /* A press that never really moved is a choice, not a throw. A fingertip
         rolls further than a mouse does while being held still, so it is given
         more room before its tap stops counting as one. */
      if (travel < (e.pointerType === "touch" ? TOUCH_SLOP : CLICK_SLOP)) {
        const hit = pick(e);
        vYaw = 0;
        vPitch = 0;
        onSelectRef.current(hit && hit === selectedRef.current ? null : hit);
      }
    };

    const onLeave = () => {
      // The cursor has left the canvas entirely, so the crust closes.
      onPlanet = false;
      if (dragging || hovered === null) return;
      hovered = null;
      onHoverRef.current?.(null);
    };

    el.addEventListener("pointerdown", onDown);
    el.addEventListener("pointermove", onMove);
    el.addEventListener("pointerup", onUp);
    el.addEventListener("pointercancel", onUp);
    el.addEventListener("pointerleave", onLeave);

    /* THE WALL'S LIGHT GOES OUT OVER THE GLOBE (lib/latticeQuiet's zones), as
       it does over the landing's hologram: the planet answers the pointer
       itself - the continents light, the crater opens - and the tile wall
       denting and lighting behind it at the same time was two answers to one
       pointer. The zone is the halo as size() fits it, in tangent
       units from the eye line; frame() turns it into the page's pixels, since
       the page scrolls the canvas under it. */
    let zoneT: { up: number; down: number; half: number; top: number; tV: number } | null = null;
    const quietOver = () => {
      if (!zoneT) return;
      const r = host.getBoundingClientRect();
      const px = r.height / (2 * zoneT.tV); // pixels per tangent unit
      const eyeY = r.top + zoneT.top * px;
      const cx = r.left + r.width / 2;
      setQuietZone("agencies-globe", {
        left: cx - zoneT.half * px,
        right: cx + zoneT.half * px,
        top: eyeY - zoneT.up * px,
        bottom: eyeY + zoneT.down * px,
      });
    };

    // An arrow rather than a declaration: a hoisted `function` could in
    // principle run before the null guard above, so TypeScript drops what it
    // knows about `host` inside one.
    const size = () => {
      const w = host.clientWidth;
      const h = host.clientHeight;
      if (!w || !h) return;
      renderer.setSize(w, h, false);
      camera.aspect = w / h;

      /* Solve the distance at which the halo's silhouette just fits. The
         vertical half-angle is fixed by the FOV; the horizontal one follows
         from the aspect, and on a portrait canvas it is the smaller of the two.
         Whichever binds, back off by the margin and put the camera where
         asin(HALO_R / z) lands exactly there. */
      /* Worked in tangent space: the frame spans a fixed 2tan(halfV) vertically
         (that is the zoom), and the solve finds the nearest distance at which
         the halo fits in the height and the lens's reach in the width. */
      const tV = Math.tan(((FOV / 2) * Math.PI) / 180);
      const tH = tV * camera.aspect;
      const m = Math.tan(FIT_MARGIN);
      const haloAt = (d: number) => Math.tan(Math.asin(Math.min(0.999, HALO_R / d)));
      const wideAt = (d: number) => SIDE_REACH / (d - SIDE_REACH * 0.5);
      const fits = (d: number) =>
        haloAt(d) + m <= tV && Math.max(haloAt(d), wideAt(d)) + m <= tH;
      let lo = SIDE_REACH + 0.2;
      let hi = 40;
      for (let i = 0; i < 40; i++) {
        const mid = (lo + hi) / 2;
        if (fits(mid)) hi = mid;
        else lo = mid;
      }
      camera.position.z = hi;
      const halo = haloAt(hi);
      zoneT = { up: halo, down: halo, half: halo, top: tV, tV };
      camera.updateProjectionMatrix();
    };
    const ro = new ResizeObserver(size);
    ro.observe(host);
    size();

    if (import.meta.env.DEV) {
      // Diagnostic handle: lets a test read what the globe actually believes
      // about its own orientation, rather than inferring it from pixels.
      (window as unknown as Record<string, unknown>).__globe = {
        rot: () => ({ x: globe.rotation.x, y: globe.rotation.y }),
        target: () => target,
        facing: () =>
          Object.fromEntries(
            [...facing].map(([k, v]) => [
              k,
              {
                lat: (Math.asin(v.y) * 180) / Math.PI,
                lon: (Math.atan2(v.x, v.z) * 180) / Math.PI,
              },
            ]),
          ),
        selected: () => selectedRef.current,
        crater: () => ({
          on: crater.get(),
          ready: crater.ready(),
          onPlanet,
          depth,
          dir: craterUniforms.uCraterDir.value.toArray(),
        }),
        /* The hologram's state, and a way to flip it from inside the bundle -
           a console import of lib/hologram can be a second copy of the module
           after a hot reload, which the globe would never hear. */
        hologram: () => ({
          ready: hologram.ready(),
          on: hologram.get(),
          t: holoT,
        }),
        setHologram: (on: boolean) => hologram.set(on),
        /* The third egg's state and switch, for the same reason. */
        sharpen: () => ({
          ready: sharpen.ready(),
          on: sharpen.get(),
          t: sharpT,
          conv: convT,
          tear: tearOn,
          lens: lensShow,
          ring: ringIn,
        }),
        setSharpen: (on: boolean) => sharpen.set(on),
        /* The hex planet's egg, and whether the crust is still veiled. */
        hexGlobe: () => ({ ready: hexGlobe.ready(), on: hexGlobe.get(), veiled: bootVeil }),
        setHexGlobe: (on: boolean) => hexGlobe.set(on),
        /** The home ring's centre on screen, in CSS px from the canvas's top
         *  left, and whether it is on the near side - for aiming a click. */
        ringScreen: () => {
          const home = facing.get(HOME);
          if (!home) return null;
          const p = home.clone().multiplyScalar(1.035);
          globe.localToWorld(p);
          const near = p.clone().normalize().dot(camera.position.clone().sub(p).normalize()) > 0;
          p.project(camera);
          const r = el.getBoundingClientRect();
          return { x: r.left + ((p.x + 1) / 2) * r.width, y: r.top + ((1 - p.y) / 2) * r.height, near };
        },
        field: () => ({
          n: N,
          built: !!points,
          visible: !!points && points.visible,
          // drawRange starts at Infinity, which means "all of them" and reads
          // as null once it has been through JSON.
          drawn: fieldGeo
            ? Math.min(N, fieldGeo.drawRange.count)
            : 0,
          slow,
          trimmed,
        }),
        /* The single most useful lever here: open the crater at a chosen
           bearing with no pointer involved, so the shader can be checked
           against a known direction instead of against whatever the mouse
           happened to be over. Pass null to hand it back to the press. */
        forceCrater: (d: number | null, x = 0, y = 0, z = 1) => {
          force = d === null ? null : Math.max(0, Math.min(CRATER_DEPTH, d));
          if (d !== null) wantDir.set(x, y, z).normalize();
        },
      };
    }

    /* EVERY RATE BELOW IS PER 60Hz FRAME, converted to the frame actually
       served. Written as raw per-frame multipliers this ran at double speed on
       a 120Hz display and at a crawl on a throttled tab - the globe's weight is
       supposed to be a property of the globe, not of the monitor. */
    const STEP = 1000 / 60;
    /* `approach` - an exponential of `k` per 60Hz frame, over `steps` frames -
       lives in lib/pointerDent, shared with the homepage's live lattice. */
    let last = performance.now();
    /** 0..1: how far the scan line has rebuilt the planet as light. */
    let holoT = 0;
    /* The sharpening hologram: how far its scan line has climbed (0..1), how
       long it has stood in hex cells at the top (ms), and how far the
       sharpening line has climbed after that (0..1). */
    let sharpT = 0;
    let sharpHeld = 0;
    let convT = 0;
    /** 0..1: the home ring coming in (`ringHeld`), and its own resting or lit
     *  strength, which `paint` eases and this scales. */
    let ringIn = 0;
    let ringLit = 0.5;
    /** Whether the interference drew anything last frame: it keeps being
     *  updated until its trail has settled, even after the pointer has gone. */
    let tearOn = false;

    function frame(now: number) {
      raf = requestAnimationFrame(frame);
      quietOver();
      // Clamped: coming back to a backgrounded tab hands over one enormous
      // delta, and without this the globe teleports on the first frame. The
      // unclamped figure is kept, because the budget guard below wants to know
      // exactly how bad a frame was rather than how far to move things.
      // NEVER BELOW ZERO, though: a frame's timestamp is its vsync, which can
      // come before the performance.now() the loop was (re)started with - by
      // ~80ms after the page's setup. That negative step ran every rate
      // backwards.
      const rawDt = Math.max(0, now - last);
      const steps = Math.min(4, rawDt / STEP);
      last = now;

      if (target) {
        const k = approach(0.085, steps);
        yaw += (target.yaw - yaw) * k;
        pitch += (target.pitch - pitch) * k;
        if (
          Math.abs(target.yaw - yaw) < 0.002 &&
          Math.abs(target.pitch - pitch) < 0.002
        ) {
          target = null;
        }
      } else if (!dragging) {
        yaw += vYaw * steps;
        pitch = THREE.MathUtils.clamp(
          pitch + vPitch * steps,
          -PITCH_LIMIT,
          PITCH_LIMIT,
        );
        const decay = Math.pow(DECAY, steps);
        vYaw *= decay;
        vPitch *= decay;
        if (Math.abs(vYaw) < STILL) vYaw = 0;
        if (Math.abs(vPitch) < STILL) vPitch = 0;
        /* Righting itself: pitch creeps back to the resting tilt, so a thrown
           globe comes to rest on its axis however wildly it was spun.

           NOT while a continent is chosen. The ease above framed that
           continent, and this creep would spend the next second quietly
           undoing the framing and carrying it back off the middle - which
           reads as the globe rejecting the selection. */
        if (!selectedRef.current) {
          pitch += (PITCH_REST - pitch) * approach(0.035, steps);
          // ...and once it is still, it drifts.
          if (!reduce && vYaw === 0) yaw += IDLE * steps;
        }
      }

      globe.rotation.y = yaw;
      globe.rotation.x = pitch;

      const holoOn = hologram.get();
      const sharpOn = sharpen.get();

      /* THE HOLOGRAM. Comes back down straight away when switched off. Under reduced motion it simply
         changes, with no sweep to watch. */
      // (and only once the sharpening hologram has gone back down, if it was up)
      const holoWant = holoOn && sharpT === 0 ? 1 : 0;
      if (reduce) holoT = holoOn ? 1 : 0;
      else if (holoT !== holoWant) {
        const d = (steps * STEP) / HOLO_MS;
        holoT = holoWant > holoT ? Math.min(1, holoT + d) : Math.max(0, holoT - d);
      }
      const holoEase = THREE.MathUtils.smoothstep(holoT, 0, 1);
      const sweep = SWEEP_LO + (SWEEP_HI - SWEEP_LO) * holoEase;
      hexClip.constant = -sweep;
      holoUniforms.uSweep.value = sweep;
      holoUniforms.uTime.value = now / 1000;
      holoGroup.visible = holoT > 0;
      holoBody.visible = holoT > 0;
      (holoBody.material as THREE.MeshBasicMaterial).opacity = 0.94 * holoEase;
      const midSweep = holoT > 0 && holoT < 1;
      scanRing.visible = midSweep;
      if (midSweep) {
        scanRing.position.y = sweep;
        // The sphere's cross-section at this height, a hair outside the land.
        const rr = Math.sqrt(Math.max(0, 1.03 * 1.03 - sweep * sweep));
        scanRing.scale.setScalar(Math.max(0.001, rr));
      }

      /* THE SHARPENING HOLOGRAM. The same climb as the hologram's, once the
         hologram (if it was up) has gone back down; then SHARP_HOLD in hex cells at the top; then the sharpening
         line. Off, the scan line runs back down over what has sharpened.
         Under reduced motion it simply changes, straight to light. */
      const frameMs = steps * STEP;
      const sharpWant = sharpOn && holoT === 0 ? 1 : 0;
      if (reduce) sharpT = sharpOn ? 1 : 0;
      else if (sharpT !== sharpWant) {
        const d = frameMs / SHARP_MS;
        sharpT = sharpWant > sharpT ? Math.min(1, sharpT + d) : Math.max(0, sharpT - d);
      }
      if (reduce) convT = sharpOn ? 1 : 0;
      else if (sharpOn && sharpT >= 1) {
        sharpHeld += frameMs;
        if (sharpHeld >= SHARP_HOLD) convT = Math.min(1, convT + frameMs / SHARP_CONVERT_MS);
      }
      if (sharpT === 0) {
        sharpHeld = 0;
        convT = 0; // the next time, it comes in as cells again
      }
      const sharpEase = THREE.MathUtils.smoothstep(sharpT, 0, 1);
      const sharpSweep = SWEEP_LO + (SWEEP_HI - SWEEP_LO) * sharpEase;
      sharpU.uSweep.value = sharpSweep;
      // parked over the top once it has passed, so nothing is left half cells
      sharpU.uConv.value = convT >= 1 ? SWEEP_HI + 1 : SWEEP_LO + (SWEEP_HI - SWEEP_LO) * THREE.MathUtils.smoothstep(convT, 0, 1);
      sharpGroup.visible = sharpT > 0;
      placeLens(steps);
      /* What it shares with the hologram - the crust's clip, the navy body, the
         scan ring - it takes over while it is up. */
      // the body climbs with this globe's line, and with no other's
      bodyClip.constant = sharpT > 0 ? Math.max(sweep, sharpSweep) : SWEEP_HI + 1;
      if (sharpT > 0) {
        hexClip.constant = -Math.max(sweep, sharpSweep);
        holoBody.visible = true;
        (holoBody.material as THREE.MeshBasicMaterial).opacity = 0.94 * Math.max(holoEase, sharpEase);
        if (sharpT < 1) {
          scanRing.visible = true;
          scanRing.position.y = sharpSweep;
          const rr = Math.sqrt(Math.max(0, 1.03 * 1.03 - sharpSweep * sharpSweep));
          scanRing.scale.setScalar(Math.max(0.001, rr));
        }
      }

      /* THE BOOT VEIL (see THE DEFAULT LOOK). The crust's clip parked over the
         top of the planet, so none of it draws: the default climbs up
         on an empty stage, the way the
         landing's objects load. Let go for good the first time it is not
         wanted, and from then on the clip is the scan lines' alone. */
      if (bootVeil) {
        if (sharpT >= 1 || hologram.get() || hexGlobe.get()) bootVeil = false;
        else hexClip.constant = -(SWEEP_HI + 1);
      }
      /* The home ring marks the planet, so it waits for one: alone on the
         empty stage it read as a stray loop of light. And not merely for the
         climb to start, as it once did - over a planet still a sliver it
         floated just the same - but for the page's first globe to have
         sharpened: it comes in last (`ringHeld`). */
      if (ringHeld && (convT >= 1 || hologram.get() || hexGlobe.get())) ringHeld = false;
      if (reduce || ringHeld) ringIn = ringHeld ? 0 : 1;
      else ringIn = Math.min(1, ringIn + frameMs / RING_IN_MS);
      if (ring) ring.visible = ringIn > 0;

      /* The pointer's interference, while the sharpening hologram is up (and
         until its trail has settled after). Over the planet's disc on screen,
         reaching a share of its radius. */
      if (sharpT > 0 || tearOn) {
        const cssW = el.clientWidth; // the canvas fills the host
        const cssH = el.clientHeight;
        tearC.set(0, 0, 0).project(camera);
        tearE.copy(camera.position).normalize().cross(camera.up).normalize().multiplyScalar(1.05).project(camera);
        const cx = (tearC.x + 1) * 0.5 * cssW;
        const cy = (1 - tearC.y) * 0.5 * cssH;
        const radius = Math.hypot(((tearE.x - tearC.x) * cssW) / 2, ((tearE.y - tearC.y) * cssH) / 2);
        const over =
          tearPtr.on && sharpT > 0 && !reduce && Math.hypot(tearPtr.x - cx, tearPtr.y - cy) < radius * 1.05;
        tearOn = tear.update(
          tearPtr.x,
          tearPtr.y,
          over,
          now,
          Math.min(0.1, rawDt / 1000),
          cssH,
          Math.max(SHARP_TEAR_MIN, SHARP_TEAR * radius),
        );
      }

      /* The crust yields and recovers on the same frame-rate-independent
         approach every other rate in this file uses. Clamped at CRATER_DEPTH so
         the shell can never be pushed through itself and turn inside out. */
      /* `crater.get()` is re-checked here rather than trusted from the last
         pointer event: disarming with the cursor sitting still on the planet
         would otherwise leave `over` true and the hole standing open. */
      const wantDepth =
        force !== null
          ? force
          : onPlanet && crater.get()
            ? CRATER_DEPTH
            : 0;
      depth += (wantDepth - depth) * approach(
        wantDepth > depth ? CRATER_OPEN : CRATER_SHUT,
        steps,
      );
      if (depth < 1e-4) depth = 0;
      craterUniforms.uCraterDepth.value = depth;
      craterUniforms.uCraterShade.value = depth / CRATER_DEPTH;

      const dir = craterUniforms.uCraterDir.value;
      dir.lerp(wantDir, approach(CRATER_TURN, steps));
      // A lerp straight through the centre of the globe would leave a zero
      // vector, and normalizing that paints NaN across the whole crust.
      if (dir.lengthSq() < 1e-8) dir.copy(wantDir);
      else dir.normalize();

      /* THE CLOUD COSTS NOTHING WHILE THE CRUST IS SHUT, which is what lets it
         sit in the one rAF this component already runs: no step, no upload, and
         nothing submitted to draw. */
      if (points) {
        const live = depth > 1e-4;
        points.visible = live;
        if (live) stepField(steps);

        if (live) {
          if (rawDt > SLOW_MS) slow++;
          else if (slow > 0) slow--;
          if (slow >= SLOW_STOP) {
            // Out of road: put the egg away and leave the instrument alone -
            // for good, so the hologram going down cannot hand it back.
            craterSpent = true;
            syncCrater();
          } else if (!trimmed && slow >= SLOW_TRIM && fieldGeo) {
            /* Half the cloud, for nothing: `setDrawRange` submits fewer motes
               without touching a buffer, and the step loop below follows it. */
            trimmed = true;
            N = Math.max(600, N >> 1);
            fieldGeo.setDrawRange(0, N);
          }
        } else if (slow) {
          slow = 0;
        }
      }

      paint(approach(0.18, steps));
      if (tearOn) {
        renderer.render(scene, camera);
        tear.apply();
      } else {
        renderer.render(scene, camera);
      }
    }
    frame(last);

    const onVis = () => {
      cancelAnimationFrame(raf);
      if (document.hidden) return;
      last = performance.now(); // don't bill the globe for time spent hidden
      frame(last);
    };
    document.addEventListener("visibilitychange", onVis);

    return () => {
      disposed = true;
      // Withdraw the crater before anything it drives is torn down. It also
      // puts the egg itself out, so leaving the page is a disarm.
      offHologram(); // first, or the hologram's own withdrawal would re-run it
      offSharpen(); // and the third egg's, for the same reason
      offHoloForSharp();
      offSharpForHolo();
      // Before any look is withdrawn, or the default would bring one back.
      offDefault.forEach((off) => off());
      offHexForHolos();
      offHolosForHex.forEach((off) => off());
      crater.allow(false);
      hologram.allow(false); // likewise: leaving the page switches it off
      sharpen.allow(false); // and the third
      hexGlobe.allow(false); // and the hex planet's egg
      el.removeEventListener("pointermove", onTearMove);
      el.removeEventListener("pointerleave", onTearLeave);
      tear.dispose();
      cancelAnimationFrame(raf);
      setQuietZone("agencies-globe", null); // the wall has its light back
      document.removeEventListener("visibilitychange", onVis);
      ro.disconnect();
      el.removeEventListener("pointerdown", onDown);
      el.removeEventListener("pointermove", onMove);
      el.removeEventListener("pointerup", onUp);
      el.removeEventListener("pointercancel", onUp);
      el.removeEventListener("pointerleave", onLeave);
      faceRegion.current = null;
      /* THREE.Points IS NOT A THREE.Mesh - both descend from Object3D and
         neither from the other - so the traverse below walks straight past the
         cloud and its buffers and its program would leak on every visit to this
         page. Taken out by hand, first. */
      if (points) {
        globe.remove(points);
        points.geometry.dispose();
        (points.material as THREE.Material).dispose();
        points = null;
        fieldGeo = null;
        rest = pos = vel = swirl = null;
        spd = null;
      }
      scene.traverse((o) => {
        if (o instanceof THREE.Mesh) {
          o.geometry.dispose();
          const m = o.material;
          if (Array.isArray(m)) m.forEach((x) => x.dispose());
          else m.dispose();
        }
      });
      renderer.dispose();
      el.remove();
    };
  }, []);

  // Turning to the chosen continent is driven by the prop rather than by the
  // click, so the panel's own controls move the globe too.
  useEffect(() => {
    faceRegion.current?.(selected);
  }, [selected]);

  /* ---- WHY THIS ONE ELEMENT DECLINES THE BROWSER'S PAN ----
     The browser owns panning by default, so a finger drag here fired
     pointerdown, was claimed for a scroll the moment it moved, and arrived as
     POINTERCANCEL with no further moves - the same asymmetry the wand hit (see
     index.css, WHY A FINGER COULD TAP THE STICK ACROSS THE SCREEN). The globe
     could not be spun by hand at all, egg or no egg.

     `touch-action: none` on the HOST ALONE rather than on the page: this is a
     viewport the reader turns, and taking the pan away inside its bounds is
     what makes that possible, while Agencies goes on scrolling everywhere else.
     The globe is never full-bleed - `Agencies.tsx` gives it a fixed box - so
     there is always page either side of it to scroll by. */
  return (
    <div
      ref={hostRef}
      className="h-full w-full"
      style={{ touchAction: "none" }}
      aria-hidden="true"
    />
  );
}

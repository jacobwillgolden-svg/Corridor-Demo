import * as T from 'three';
import { createPaper } from '../cube/block';
import { createFace, pageTexture, type FaceState } from './face';

export type Mood = 'waiting' | 'hearing' | 'thinking' | 'speaking';

// Steve's joints and limb sizes, in his pixels. Head is about as wide as the torso.
const HEAD = 8.6;
const BODY = { w: 8, h: 12, d: 4 };
const ARM = { w: 4, h: 12, d: 4 };
const LEG = { w: 4, h: 12, d: 4 };
const NECK = 24;
const SHOULDER_Y = 23.15;
const HIP_Y = 12;
const HEIGHT = NECK + HEAD;
const FRONT = BODY.d / 2;

const clamp = T.MathUtils.clamp;
const lerp = T.MathUtils.lerp;

type Pose = {
  bodyYaw: number; bodyPitch: number; bodyRoll: number; breath: number; shift: number;
  headYaw: number; headPitch: number; headRoll: number;
  lArm: number; rArm: number; lArmZ: number; rArmZ: number;
  lElbow: number; rElbow: number; lElbowY: number; rElbowY: number;
  lWrist: number; rWrist: number; lWristZ: number; rWristZ: number;
  lLeg: number; rLeg: number;
};

const restPose = (): Pose => ({
  bodyYaw: 0, bodyPitch: .05, bodyRoll: 0, breath: 0, shift: 0,
  headYaw: 0, headPitch: -.08, headRoll: 0,
  lArm: .1, rArm: .1, lArmZ: -.34, rArmZ: .34,
  lElbow: -.12, rElbow: -.12, lElbowY: 0, rElbowY: 0,
  lWrist: 0, rWrist: 0, lWristZ: 0, rWristZ: 0,
  lLeg: 0, rLeg: 0,
});

function box(w: number, h: number, d: number, material: T.Material, y = 0) {
  const mesh = new T.Mesh(new T.BoxGeometry(w, h, d), material);
  mesh.position.y = y;
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  return mesh;
}

function outline(mesh: T.Mesh, color = '#dceeff') {
  const edges = new T.LineSegments(
    new T.EdgesGeometry(mesh.geometry),
    new T.LineBasicMaterial({ color, transparent: true, opacity: .42 }),
  );
  mesh.add(edges);
  return edges;
}

function plate(shape: T.Shape, depth: number, material: T.Material) {
  const geometry = new T.ExtrudeGeometry(shape, { depth, bevelEnabled: false, curveSegments: 1 });
  geometry.translate(0, 0, -depth);
  const mesh = new T.Mesh(geometry, material);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  return mesh;
}

function rim(mesh: T.Mesh, shape: T.Shape, z: number) {
  const line = new T.LineLoop(
    new T.BufferGeometry().setFromPoints(shape.getPoints().map(point => new T.Vector3(point.x, point.y, z))),
    new T.LineBasicMaterial({ color: '#dceeff', transparent: true, opacity: .42 }),
  );
  mesh.add(line);
}

function poly(points: [number, number][]) {
  const shape = new T.Shape();
  shape.moveTo(points[0][0], points[0][1]);
  for (let i = 1; i < points.length; i++) shape.lineTo(points[i][0], points[i][1]);
  shape.closePath();
  return shape;
}

export function createClerk() {
  const paper = createPaper();
  const face = createFace();
  const pageMap = pageTexture();
  const suit = new T.MeshLambertMaterial({ color: '#141820' });
  const suitDark = new T.MeshLambertMaterial({ color: '#0d1016' });
  const shirt = new T.MeshLambertMaterial({ color: '#f4f1ea' });
  const glove = new T.MeshLambertMaterial({ color: '#fffefa' });
  const shoe = new T.MeshLambertMaterial({ color: '#0a0c10' });
  const button = new T.MeshLambertMaterial({ color: '#dceeff' });
  const tieMat = new T.MeshStandardMaterial({
    color: '#00c4ff', emissive: '#00c4ff', emissiveIntensity: .45, roughness: .35, metalness: .05,
  });
  const pageMat = new T.MeshLambertMaterial({ map: pageMap, side: T.DoubleSide });
  const faceMat = new T.MeshStandardMaterial({
    map: face.texture, emissive: '#ffffff', emissiveMap: face.emissive, emissiveIntensity: .85, roughness: .72,
  });

  const root = new T.Group();
  const body = new T.Group();
  body.position.y = HIP_Y;
  root.add(body);

  // The legs turn and shift with the body, so they stay under it.
  const stance = new T.Group();
  root.add(stance);

  const torso = box(BODY.w, BODY.h, BODY.d, suit, BODY.h / 2);
  outline(torso);
  body.add(torso);
  const yoke = box(8.7, 1.35, 3.96, suit, 11.32);
  body.add(yoke);
  const neckBack = box(3.15, .62, .85, suit, 12.08);
  neckBack.position.z = -1.52;
  body.add(neckBack);

  const shirtShape = poly([
    [-1.28, 11.28], [1.28, 11.28], [.16, 2.18], [-.16, 2.18],
  ]);
  const shirtFront = plate(shirtShape, .08, shirt);
  shirtFront.position.z = FRONT + .03;
  body.add(shirtFront);

  const collarLShape = poly([
    [-1.42, 11.38], [0, 11.38], [-.06, 10.48], [-1.12, 10.12],
  ]);
  const collarRShape = poly([
    [0, 11.38], [1.42, 11.38], [1.12, 10.12], [.06, 10.48],
  ]);
  const collarL = plate(collarLShape, .12, shirt);
  const collarR = plate(collarRShape, .12, shirt);
  collarL.position.z = FRONT + .1;
  collarR.position.z = FRONT + .1;
  // White this close to white catches its own shadow as stripes.
  [shirtFront, collarL, collarR].forEach(piece => { piece.receiveShadow = false; });
  body.add(collarL, collarR);

  // One right triangle a side: straight down the opening, straight across the top, one long slant to the button.
  const lapelLShape = poly([[-1.22, 12], [-3.45, 12], [0, 1.1]]);
  const lapelRShape = poly([[1.22, 12], [0, 1.1], [3.45, 12]]);
  const lapelL = plate(lapelLShape, .12, suitDark);
  const lapelR = plate(lapelRShape, .12, suitDark);
  lapelL.position.z = FRONT + .055;
  lapelR.position.z = FRONT + .055;
  rim(lapelL, lapelLShape, .02);
  rim(lapelR, lapelRShape, .02);
  body.add(lapelL, lapelR);

  const buttonA = box(.58, .58, .26, button, .88);
  buttonA.position.z = FRONT + .2;
  body.add(buttonA);

  const tie = new T.Group();
  const knotShape = poly([
    [-.78, 10.78], [.78, 10.78], [.5, 10.08], [-.5, 10.08],
  ]);
  const knot = plate(knotShape, .32, tieMat);
  knot.position.z = FRONT + .24;
  const bladeShape = poly([
    [-.32, 0], [.32, 0], [.7, -5.25], [.52, -6.3], [0, -7.95], [-.52, -6.3], [-.7, -5.25],
  ]);
  const blade = plate(bladeShape, .22, tieMat);
  blade.position.set(0, 10.06, FRONT + .22);
  tie.add(knot, blade);
  body.add(tie);

  const neck = new T.Group();
  neck.position.y = NECK - HIP_Y;
  body.add(neck);

  const head = paper.mesh(2);
  head.scale.setScalar(HEAD);
  head.position.y = HEAD / 2 + .16;
  head.castShadow = true;
  head.receiveShadow = true;
  neck.add(head);
  const facePlane = new T.Mesh(new T.PlaneGeometry(HEAD * .94, HEAD * .94), faceMat);
  facePlane.position.set(0, HEAD / 2 + .16, HEAD / 2 + .06);
  neck.add(facePlane);

  const riffle = [0, 1].map(i => {
    const sheet = new T.Mesh(new T.PlaneGeometry(HEAD * .92, HEAD * .92), pageMat);
    sheet.position.set(HEAD / 2 + .04, HEAD / 2 + .16, .08 - i * .06);
    sheet.rotation.y = Math.PI / 2;
    sheet.visible = false;
    neck.add(sheet);
    return sheet;
  });

  const torn = new T.Mesh(new T.PlaneGeometry(HEAD * .96, HEAD * .96), pageMat);
  torn.visible = false;
  torn.castShadow = true;
  root.add(torn);

  function limb(side: -1 | 1) {
    const hip = new T.Group();
    hip.position.set(side * BODY.w / 4, HIP_Y, 0);
    const leg = box(LEG.w - .04, LEG.h, LEG.d, suit, -LEG.h / 2);
    outline(leg);
    hip.add(leg);
    const foot = box(LEG.w - .02, 1.15, LEG.d + .7, shoe, -LEG.h + .58);
    foot.position.z = .28;
    hip.add(foot);
    stance.add(hip);

    const shoulder = new T.Group();
    shoulder.position.set(side * 5.15, SHOULDER_Y - HIP_Y, 0);
    const upper = box(ARM.w, ARM.h / 2 + 1.1, ARM.d, suit, -ARM.h / 4 + .4);
    outline(upper);
    shoulder.add(upper);
    const elbow = new T.Group();
    elbow.position.y = -ARM.h / 2;
    const lower = box(ARM.w - .15, ARM.h / 2 - .55, ARM.d - .15, suit, -(ARM.h / 2 - .55) / 2);
    outline(lower);
    elbow.add(lower);
    const wrist = new T.Group();
    wrist.position.y = -ARM.h / 2;
    const cuff = box(ARM.w + .28, 1.05, ARM.d + .28, shirt, .42);
    wrist.add(cuff);
    const hand = box(3.55, 2.35, 3.35, glove, -1.18);
    outline(hand);
    wrist.add(hand);
    elbow.add(wrist);
    shoulder.add(elbow);
    body.add(shoulder);
    return { hip, shoulder, elbow, wrist };
  }

  const left = limb(-1);
  const right = limb(1);

  const glow = new T.PointLight('#00c4ff', 0, 7, 1.6);
  glow.position.set(-2.4, 18, 3.2);
  root.add(glow);

  let mood: Mood = 'waiting';
  let voice = 0;
  let voiceHold = 0;
  let refuseAge = 99;
  let lockAge = 99;
  let shredAge = 99;
  let blink = 0;
  let nextBlink = 2.4;
  let lookX = 0, lookY = 0, lookTX = 0, lookTY = 0, nextLook = 1.2;
  let time = 0;
  const current = restPose();
  const target = restPose();
  const gaze = new T.Vector3();
  const headWorld = new T.Vector3();
  const local = new T.Vector3();

  function apply(pose: Pose) {
    body.rotation.set(pose.bodyPitch, pose.bodyYaw, pose.bodyRoll);
    body.position.y = HIP_Y + pose.breath;
    body.position.x = pose.shift;
    stance.rotation.y = pose.bodyYaw;
    stance.position.x = pose.shift;
    neck.rotation.set(pose.headPitch, pose.headYaw, pose.headRoll);
    left.shoulder.rotation.set(pose.lArm, 0, pose.lArmZ);
    right.shoulder.rotation.set(pose.rArm, 0, pose.rArmZ);
    left.elbow.rotation.set(pose.lElbow, pose.lElbowY, 0);
    right.elbow.rotation.set(pose.rElbow, pose.rElbowY, 0);
    left.wrist.rotation.set(pose.lWrist, 0, pose.lWristZ);
    right.wrist.rotation.set(pose.rWrist, 0, pose.rWristZ);
    left.hip.rotation.x = pose.lLeg;
    right.hip.rotation.x = pose.rLeg;
  }

  function mixPose(dt: number, still: boolean) {
    const k = still ? 1 : 1 - Math.exp(-dt * 9);
    (Object.keys(current) as (keyof Pose)[]).forEach(key => {
      current[key] = lerp(current[key], target[key], k);
    });
    apply(current);
  }

  function gestureAt(t: number) {
    return Math.sin(t * 1.6) * .08;
  }

  return {
    root,
    height: HEIGHT,
    mood(value: Mood) { mood = value; },
    voice(level: number) {
      voice = clamp(level, 0, 1);
      voiceHold = .12;
    },
    refuse() { refuseAge = 0; },
    confirm() { lockAge = 0; },
    shred() { shredAge = 0; },
    busy() { return refuseAge < 1.7 || lockAge < 1.15 || shredAge < 1.35; },
    update(dt: number, still: boolean, camera: T.Camera, _pointer: T.Vector2, _chain: T.Vector3, _cursor: T.Vector3 | null) {
      time += still ? 0 : dt;
      voiceHold = Math.max(0, voiceHold - dt);
      if (voiceHold <= 0) voice = lerp(voice, 0, still ? 1 : 1 - Math.exp(-dt * 8));
      refuseAge += dt;
      lockAge += dt;
      shredAge += dt;

      if (!still) {
        nextBlink -= dt;
        if (blink > 0) blink = Math.max(0, blink - dt * 8);
        else if (nextBlink <= 0) { blink = 1; nextBlink = 2.2 + (Math.sin(time * 1.7) + 1) * 1.1; }
        nextLook -= dt;
        if (mood === 'thinking') {
          lookTX = 0;
          lookTY = .35;
        } else {
          lookTX = 0;
          lookTY = 0;
        }
        lookX = lerp(lookX, lookTX, 1 - Math.exp(-dt * 3));
        lookY = lerp(lookY, lookTY, 1 - Math.exp(-dt * 3));
      } else {
        blink = 0;
        lookX = lookY = 0;
      }

      Object.assign(target, restPose());
      target.breath = still ? 0 : Math.sin(time * .7) * .05;

      neck.getWorldPosition(headWorld);
      let lookAt = camera.position;
      if (mood === 'thinking') lookAt = local.set(headWorld.x, headWorld.y - 2.2, headWorld.z + 4);
      gaze.copy(lookAt).sub(headWorld);
      const yaw = Math.atan2(gaze.x, gaze.z);
      const pitch = Math.atan2(-gaze.y, Math.hypot(gaze.x, gaze.z));
      target.bodyYaw = clamp(yaw * .22, -.28, .28);
      target.headYaw = clamp(yaw - target.bodyYaw, -.45, .45);
      target.headPitch = clamp(pitch, -.28, .22) - .04;

      if (mood === 'waiting') {
        target.headPitch = -.08;
        target.headYaw *= .28;
      }
      if (mood === 'hearing') {
        target.bodyPitch = .09;
        target.headRoll = .07;
        target.headPitch = -.05;
      }
      if (mood === 'thinking') {
        target.headPitch = .08;
        target.headYaw *= .2;
        target.lArm = -.38;
        target.lArmZ = .62;
        target.lElbow = -1.38;
        target.lElbowY = -.72;
        target.rArm = -.5;
        target.rArmZ = -.42;
        target.rElbow = -1.95;
        target.rElbowY = 0;
        target.rWrist = .1;
      }
      if (mood === 'speaking') {
        const gesture = still ? 0 : gestureAt(time);
        target.lArm = .1;
        target.lArmZ = -.34;
        target.lElbow = -.12;
        target.lElbowY = 0;
        target.rArm = -.72 + gesture;
        target.rArmZ = .08;
        target.rElbow = -1.18;
        target.rElbowY = 0;
        target.rWrist = -1.05;
        target.rWristZ = .85;
        target.headPitch = -.06;
      }

      if (refuseAge < 1.7) {
        const u = refuseAge;
        const shake = still ? 0 : Math.sin(clamp(u / 1.15, 0, 1) * Math.PI * 2) * .18;
        target.headYaw += shake;
        target.headPitch = -.12;
        const fold = u < 1.15 ? 1 : clamp(1 - (u - 1.15) / .55, 0, 1);
        target.lArm = lerp(target.lArm, -.68, fold);
        target.rArm = lerp(target.rArm, -.68, fold);
        target.lArmZ = lerp(target.lArmZ, .62, fold);
        target.rArmZ = lerp(target.rArmZ, -.62, fold);
        target.lElbow = lerp(target.lElbow, -1.42, fold);
        target.rElbow = lerp(target.rElbow, -1.42, fold);
        target.lElbowY = lerp(target.lElbowY, 0, fold);
        target.rElbowY = lerp(target.rElbowY, 0, fold);
        target.lWrist = lerp(target.lWrist, 0, fold);
        target.rWrist = lerp(target.rWrist, 0, fold);
      }
      if (lockAge < 1.15) {
        const u = clamp(lockAge / 1.15, 0, 1);
        const nod = Math.sin(u * Math.PI);
        target.headPitch += nod * .28;
        target.rArm = lerp(target.rArm, -2.7, nod);
        target.rElbow = lerp(target.rElbow, -.2, nod);
        target.rArmZ = lerp(target.rArmZ, -.55, nod);
      }

      mixPose(dt, still);

      const speaking = mood === 'speaking' ? Math.max(voice, still ? .35 : .18 + .22 * (0.5 + 0.5 * Math.sin(time * 9))) : voice;
      const tearing = shredAge < 1.35;
      const blank = tearing ? clamp(1 - Math.abs(shredAge - .28) / .28, 0, 1) : 0;
      const faceState: FaceState = {
        blink: still ? 0 : blink,
        lookX: mood === 'thinking' ? lookX * .3 : lookX,
        lookY: mood === 'thinking' ? .28 : lookY,
        voice: speaking,
        time,
        blank,
        refuse: refuseAge < 1.7 ? 1 : 0,
        speaking: mood === 'speaking' ? 1 : 0,
      };
      face.draw(faceState);

      riffle.forEach((sheet, i) => {
        const on = mood === 'thinking' && !still;
        sheet.visible = on;
        if (on) sheet.rotation.z = Math.sin(time * 7 + i) * .18;
      });

      if (shredAge < 1.35) {
        torn.visible = true;
        const fly = still ? 1 : shredAge;
        torn.position.set(fly * 10, NECK + HEAD / 2 + fly * 7, fly * 5);
        torn.rotation.set(fly * 1.4, fly * 2.1, fly * .8);
        torn.scale.setScalar(1);
        if (still) torn.visible = shredAge < .05;
      } else torn.visible = false;

      let glowAmt = .38 + speaking * 1.15;
      if (lockAge < .7) glowAmt += Math.sin(clamp(lockAge / .7, 0, 1) * Math.PI) * 1.6;
      if (refuseAge < .45) glowAmt *= 1 - refuseAge / .45;
      else if (refuseAge < .9) glowAmt *= (refuseAge - .45) / .45;
      tieMat.emissiveIntensity = glowAmt;
      glow.intensity = .35 + speaking * .8 + (lockAge < .7 ? .9 : 0);
    },
    dispose() {
      paper.dispose();
      face.dispose();
      pageMap.dispose();
      [suit, suitDark, shirt, glove, shoe, button, tieMat, pageMat, faceMat].forEach(item => item.dispose());
      root.traverse(object => {
        if (object instanceof T.Mesh || object instanceof T.LineSegments) {
          object.geometry.dispose();
          const material = object.material;
          if (Array.isArray(material)) material.forEach(item => item.dispose());
        }
      });
    },
  };
}

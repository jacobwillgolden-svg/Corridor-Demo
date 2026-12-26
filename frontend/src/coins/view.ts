import {
  BackSide,
  BoxGeometry,
  Color,
  DoubleSide,
  Mesh,
  MeshBasicMaterial,
  PerspectiveCamera,
  PlaneGeometry,
  PMREMGenerator,
  Scene,
  WebGLRenderer,
  type Object3D,
  type Texture,
} from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

export type CoinView = {
  /** Once round, when money moves. */
  turn: () => void;
  dispose: () => void;
};

// The still pictures' pose, camera and light (tools/coins/coins.py), so that a model can take a picture's place unseen.
const PITCH = (-10 * Math.PI) / 180;
const YAW = (-28 * Math.PI) / 180;
const VIEW = 24;
const AWAY = { round: 5, hex: 5.25 };

const DRAG = 0.035; // Radians for each page pixel.
const PULL = 4.6; // How briskly it comes to rest.
const TAP = 10; // Page pixels, as far as a finger may slip on an iPhone. Who drags it further has turned it, and letting go is no tap.

type Stage = { renderer: WebGLRenderer; light: Texture; users: number };
let stage: Stage | null = null;

/** The room the pictures were made in: an even wall, a soft box at the upper left and a strip on the right. */
function room(): Scene {
  const scene = new Scene();
  const wall = new MeshBasicMaterial({ color: new Color(0.92, 0.95, 1).multiplyScalar(0.57), side: BackSide });
  scene.add(new Mesh(new BoxGeometry(40, 40, 40), wall));
  const boxes: [number, number, number, number, number, number][] = [
    [-3.4, 4.2, 4.4, 3.4, 3.4, 6.5],
    [4.6, -1, 1.6, 0.8, 4, 7],
  ];
  for (const [x, y, z, wide, tall, power] of boxes) {
    const box = new Mesh(
      new PlaneGeometry(wide, tall),
      new MeshBasicMaterial({ color: new Color(power, power, power), side: DoubleSide }),
    );
    box.position.set(x, y, z);
    box.lookAt(0, 0, 0);
    scene.add(box);
  }
  return scene;
}

/** One WebGL context draws every coin; each coin's own canvas gets a copy. Browsers allow only a few contexts. */
function openStage(): Stage {
  if (!stage) {
    const renderer = new WebGLRenderer({ alpha: true, antialias: true });
    renderer.setClearColor(0x000000, 0);
    const maker = new PMREMGenerator(renderer);
    const walls = room();
    const light = maker.fromScene(walls, 0.02).texture;
    maker.dispose();
    free(walls);
    stage = { renderer, light, users: 0 };
  }
  stage.users++;
  return stage;
}

function closeStage() {
  if (!stage || --stage.users > 0) return;
  stage.light.dispose();
  stage.renderer.dispose();
  stage.renderer.forceContextLoss();
  stage = null;
}

function free(root: Object3D) {
  root.traverse((part) => {
    if (!(part instanceof Mesh)) return;
    part.geometry.dispose();
    for (const material of [part.material].flat()) material.dispose();
  });
}

/** Lays the model over the still picture in `holder`. Null if the coin left the page while it loaded. */
export async function showCoin(holder: HTMLElement, url: string, gone: () => boolean): Promise<CoinView | null> {
  const { scene: coin } = await new GLTFLoader().loadAsync(url);
  if (gone()) {
    free(coin);
    return null;
  }
  const picture = holder.querySelector("img");
  const canvas = document.createElement("canvas");
  const paper = canvas.getContext("2d");
  if (!paper) throw new Error("No canvas here");
  const { renderer, light } = openStage();
  const scene = new Scene();
  scene.environment = light;
  scene.add(coin);
  const camera = new PerspectiveCamera(VIEW, 1, 0.1, 20);
  let round = false;
  coin.traverse((part) => (round ||= part.name.endsWith("-round")));
  camera.position.z = round ? AWAY.round : AWAY.hex;
  coin.rotation.order = "ZYX"; // As Blender turns things.

  // How far it is from the picture's pose, in radians. Both its sides are alike, so it may rest on either.
  let yaw = 0;
  let pitch = 0;
  let speed = 0;
  let rest = 0;
  let frame = 0;
  let last = 0;
  let held: { id: number; x: number; y: number; at: number } | null = null;
  let from = { x: 0, y: 0 }; // Where it was grabbed, and how far from there it has been.
  let dragged = 0;

  function draw() {
    const size = Math.round(holder.clientWidth * Math.min(3, window.devicePixelRatio || 1));
    // If the browser has taken the 3D away, the last drawing stays.
    if (!size || !paper || renderer.getContext().isContextLost()) return;
    if (canvas.width !== size) canvas.width = canvas.height = size;
    renderer.setSize(size, size, false);
    coin.rotation.set(PITCH + pitch, YAW + yaw, 0);
    renderer.render(scene, camera);
    paper.clearRect(0, 0, size, size);
    paper.drawImage(renderer.domElement, 0, 0, size, size);
  }

  function step(now: number) {
    const dt = Math.min(0.033, last ? (now - last) / 1000 : 0.016);
    last = now;
    if (!held) {
      speed += (-PULL * PULL * (yaw - rest) - 2 * PULL * speed) * dt;
      yaw += speed * dt;
      pitch *= Math.exp(-PULL * dt);
      if (Math.abs(yaw - rest) < 0.002 && Math.abs(speed) < 0.01 && Math.abs(pitch) < 0.002) {
        yaw = rest = rest % (2 * Math.PI);
        pitch = speed = 0;
      }
    }
    draw();
    // At rest nothing is drawn.
    frame = !held && yaw === rest && !speed && !pitch ? 0 : requestAnimationFrame(step);
  }

  function wake() {
    if (frame) return;
    last = 0;
    frame = requestAnimationFrame(step);
  }

  function grab(event: PointerEvent) {
    if (held || event.button) return;
    held = { id: event.pointerId, x: event.clientX, y: event.clientY, at: event.timeStamp };
    from = { x: event.clientX, y: event.clientY };
    dragged = 0;
    speed = 0;
    canvas.setPointerCapture(event.pointerId);
    canvas.classList.add("held-still");
    wake();
  }

  function drag(event: PointerEvent) {
    if (!held || event.pointerId !== held.id) return;
    if (event.pointerType === "mouse" && !event.buttons) return letGo(event); // A menu has kept the end of it to itself.
    dragged = Math.max(dragged, Math.hypot(event.clientX - from.x, event.clientY - from.y));
    const by = (event.clientX - held.x) * DRAG;
    yaw += by;
    pitch = Math.max(-0.6, Math.min(0.6, pitch + (event.clientY - held.y) * DRAG * 0.4));
    speed = by / Math.max(0.008, (event.timeStamp - held.at) / 1000);
    held = { id: held.id, x: event.clientX, y: event.clientY, at: event.timeStamp };
  }

  function letGo(event: PointerEvent) {
    if (!held || event.pointerId !== held.id) return;
    if (event.timeStamp - held.at > 90) speed = 0; // It was held still before it was let go.
    speed = Math.max(-14, Math.min(14, speed));
    rest = Math.round((yaw + speed / PULL) / Math.PI) * Math.PI;
    held = null;
    canvas.classList.remove("held-still");
    wake();
  }

  canvas.addEventListener("pointerdown", grab);
  canvas.addEventListener("pointermove", drag);
  canvas.addEventListener("pointerup", letGo);
  canvas.addEventListener("pointercancel", letGo);
  canvas.addEventListener("click", (event) => dragged > TAP && event.stopPropagation());
  const sizes = new ResizeObserver(() => frame || draw());
  sizes.observe(holder);
  draw();
  holder.append(canvas);
  if (picture) picture.style.visibility = "hidden";

  return {
    turn() {
      rest += 2 * Math.PI;
      wake();
    },
    dispose() {
      cancelAnimationFrame(frame);
      sizes.disconnect();
      canvas.remove();
      if (picture) picture.style.visibility = "";
      free(coin);
      closeStage();
    },
  };
}

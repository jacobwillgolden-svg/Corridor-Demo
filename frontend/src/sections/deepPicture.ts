import * as T from "three";
// Made from bridge.webp by design/break/layers.py. The depth map holds two: above, what is behind the bridge; below, the bridge.
import backUrl from "../../../design/break/bridge-back.webp?url";
import depthUrl from "../../../design/break/bridge-depth.webp?url";
import maskUrl from "../../../design/break/bridge-mask.webp?url";

/** How far the nearest thing moves against the farthest, as a share of the picture's width. */
const REACH = 0.034;
/** The depth that stays put: just behind the bridge, so the bridge moves a little and the sand in front a lot. */
const STILL = 0.3;
/** The depth of the bridge itself. */
const BRIDGE = 0.46;

const fragment = `
  uniform sampler2D picture, back, mask, depth;
  uniform vec2 shift;
  varying vec2 at;
  float behind(vec2 p) { return texture2D(depth, vec2(p.x, .5 + clamp(p.y, .002, .998) * .5)).r; }
  float bridge(vec2 p) { return texture2D(depth, vec2(p.x, clamp(p.y, .002, .998) * .5)).r; }
  void main() {
    // Behind the bridge: go down through the depths from the nearest, and stop at the first thing that moved here.
    vec2 from = at, before = at;
    float gap = -1., last = -1.;
    for (int i = 0; i <= 24; i++) {
      float level = 1. - float(i) / 24.;
      from = at - shift * (level - ${STILL});
      gap = behind(from) - level;
      if (gap >= 0.) break;
      before = from;
      last = gap;
    }
    from = mix(from, before, clamp(gap / max(gap - last, 1e-4), 0., 1.));
    vec3 color = texture2D(back, from).rgb;
    // The bridge lies over it with its own outline.
    vec2 on = at;
    for (int i = 0; i < 4; i++) on = at - shift * (bridge(on) - ${STILL});
    color = mix(color, texture2D(picture, on).rgb, texture2D(mask, on).r);
    gl_FragColor = vec4(color, 1.);
    #include <colorspace_fragment>
  }
`;

/** Draws the picture with depth over the flat one, moved by the pointer, by scrolling and a little by itself. */
export function deepen(canvas: HTMLCanvasElement, box: HTMLElement, pictureUrl: string): () => void {
  const renderer = new T.WebGLRenderer({ canvas, antialias: false, powerPreference: "low-power" });
  const scene = new T.Scene(), camera = new T.Camera();
  const geometry = new T.PlaneGeometry(2, 2);
  const shift = new T.Vector2(), want = new T.Vector2(), pointer = new T.Vector2();
  const textures: T.Texture[] = [];
  let material: T.ShaderMaterial | undefined;
  let frame = 0, last = 0, stopped = false;

  function resize() {
    renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 1.5));
    renderer.setSize(Math.max(1, box.clientWidth), Math.max(1, box.clientHeight), false);
  }
  function draw(now: number) {
    frame = 0;
    if (stopped || !material) return;
    const dt = last ? Math.min(0.1, (now - last) / 1000) : 0;
    last = now;
    const rect = box.getBoundingClientRect();
    const scrolled = T.MathUtils.clamp((rect.top + rect.height / 2) / innerHeight - 0.5, -1, 1);
    want.set(pointer.x * 0.8 + Math.sin(now * 0.00035) * 0.3, pointer.y * 0.35 + scrolled * 0.7 + Math.cos(now * 0.00027) * 0.12);
    shift.lerp(want, dt ? 1 - Math.exp(-dt * 4) : 1);
    material.uniforms.shift.value.set(shift.x * REACH, (shift.y * REACH * rect.width) / rect.height);
    const bridge = REACH * (BRIDGE - STILL) * rect.width;
    box.style.setProperty("--shift-x", `${(shift.x * bridge).toFixed(2)}px`);
    box.style.setProperty("--shift-y", `${(-shift.y * bridge).toFixed(2)}px`);
    renderer.render(scene, camera);
    canvas.style.opacity = "1";
    frame = requestAnimationFrame(draw);
  }
  function wake() {
    cancelAnimationFrame(frame);
    last = 0;
    if (!document.hidden) frame = requestAnimationFrame(draw);
  }
  function move(event: PointerEvent) {
    if (event.pointerType !== "mouse") return;
    pointer.set(1 - (event.clientX / innerWidth) * 2, (event.clientY / innerHeight) * 2 - 1);
  }
  function flat(event?: Event) {
    event?.preventDefault();
    cancelAnimationFrame(frame);
    canvas.style.opacity = "0";
    box.style.removeProperty("--shift-x");
    box.style.removeProperty("--shift-y");
  }

  const loader = new T.TextureLoader();
  Promise.all([pictureUrl, backUrl, maskUrl, depthUrl].map((url) => loader.loadAsync(url))).then(
    ([picture, back, mask, depth]) => {
      textures.push(picture, back, mask, depth);
      if (stopped) return textures.forEach((texture) => texture.dispose());
      picture.colorSpace = back.colorSpace = T.SRGBColorSpace;
      for (const texture of textures) {
        texture.wrapS = texture.wrapT = T.MirroredRepeatWrapping;
        texture.generateMipmaps = false;
        texture.minFilter = T.LinearFilter;
      }
      material = new T.ShaderMaterial({
        uniforms: {
          picture: { value: picture }, back: { value: back }, mask: { value: mask }, depth: { value: depth },
          shift: { value: new T.Vector2() },
        },
        vertexShader: "varying vec2 at; void main() { at = uv; gl_Position = vec4(position.xy, 0., 1.); }",
        fragmentShader: fragment,
        depthTest: false,
        depthWrite: false,
        toneMapped: false,
      });
      const plane = new T.Mesh(geometry, material);
      plane.frustumCulled = false;
      scene.add(plane);
      wake();
    },
    (cause) => console.warn("The bridge stays flat here.", cause),
  );

  const observer = new ResizeObserver(resize);
  observer.observe(box);
  resize();
  addEventListener("pointermove", move, { passive: true });
  document.addEventListener("visibilitychange", wake);
  canvas.addEventListener("webglcontextlost", flat);
  canvas.addEventListener("webglcontextrestored", wake);
  return () => {
    stopped = true;
    flat();
    observer.disconnect();
    removeEventListener("pointermove", move);
    document.removeEventListener("visibilitychange", wake);
    canvas.removeEventListener("webglcontextlost", flat);
    canvas.removeEventListener("webglcontextrestored", wake);
    textures.forEach((texture) => texture.dispose());
    geometry.dispose();
    material?.dispose();
    renderer.dispose();
  };
}

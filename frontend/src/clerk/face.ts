import * as T from 'three';
import { canvasTexture, rng } from '../hero/paper';

const SIZE = 512;
const PAPER = '#fffefa';
const BLUE = '#00c4ff';
const SOCKET = '#071018';

export type FaceState = {
  blink: number;
  lookX: number;
  lookY: number;
  voice: number;
  time: number;
  blank: number;
  refuse: number;
  speaking: number;
};

export function createFace() {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = SIZE;
  const ctx = canvas.getContext('2d')!;
  const glow = document.createElement('canvas');
  glow.width = glow.height = SIZE;
  const emit = glow.getContext('2d')!;
  const texture = new T.CanvasTexture(canvas);
  const emissive = new T.CanvasTexture(glow);
  texture.colorSpace = T.SRGBColorSpace;
  emissive.colorSpace = T.SRGBColorSpace;
  texture.anisotropy = 8;
  emissive.anisotropy = 8;
  const grain = rng(19);
  const noise = Array.from({ length: 700 }, () => [grain(), grain(), grain(), grain()]);
  let last = '';

  function draw(state: FaceState) {
    const key = [
      state.blink,
      state.lookX,
      state.lookY,
      state.voice,
      state.blank,
      state.refuse,
      state.speaking,
    ].map((part) => Math.round(part * 12)).join(','); // Finer steps can't be seen, and each one sends a new picture to the GPU.
    if (key === last) return;
    last = key;

    ctx.fillStyle = PAPER;
    ctx.fillRect(0, 0, SIZE, SIZE);
    emit.fillStyle = '#000';
    emit.fillRect(0, 0, SIZE, SIZE);

    ctx.fillStyle = '#262635';
    ctx.font = 'bold 28px Georgia';
    ctx.fillText('Payments desk', 36, 62);
    ctx.font = 'bold 20px monospace';
    ctx.fillText('Nº 01', 400, 60);
    ctx.fillRect(32, 76, 448, 4);

    for (const [a, b, c, d] of noise) {
      ctx.fillStyle = a > .5 ? '#ffffffaa' : '#5f544822';
      ctx.fillRect(b * SIZE, c * SIZE, 1 + d * 4, 1 + a * 2);
    }

    if (state.blank > .55) {
      texture.needsUpdate = true;
      emissive.needsUpdate = true;
      return;
    }

    const eye = 86;
    const gap = 96;
    const pad = 14;
    const cx = SIZE / 2 + state.lookX * 16;
    const cy = 236 + state.lookY * 14;
    const lid = Math.max(.12, 1 - state.blink);
    const eyeH = Math.max(12, eye * lid);
    const socketH = Math.max(18, (eye + pad * 2) * lid);

    for (const side of [-1, 1]) {
      const x = cx + side * gap;
      ctx.fillStyle = SOCKET;
      ctx.fillRect(x - (eye + pad * 2) / 2, cy - socketH / 2, eye + pad * 2, socketH);
      ctx.fillStyle = BLUE;
      ctx.fillRect(x - eye / 2, cy - eyeH / 2, eye, eyeH);
      emit.fillStyle = BLUE;
      emit.fillRect(x - eye / 2 - 4, cy - eyeH / 2 - 4, eye + 8, eyeH + 8);
    }

    const open = state.refuse > .5 ? 0 : state.speaking * state.voice;
    const mouthW = 92;
    const mouthH = state.refuse > .5 ? 8 : 12 + open * 46;
    const mouthY = 368;
    ctx.fillStyle = SOCKET;
    ctx.fillRect(cx - mouthW / 2 - 8, mouthY - mouthH / 2 - 8, mouthW + 16, mouthH + 16);
    ctx.fillStyle = BLUE;
    ctx.fillRect(cx - mouthW / 2, mouthY - mouthH / 2, mouthW, mouthH);
    emit.fillStyle = BLUE;
    emit.fillRect(cx - mouthW / 2 - 3, mouthY - mouthH / 2 - 3, mouthW + 6, mouthH + 6);

    ctx.fillStyle = '#3a4458';
    ctx.font = 'bold 18px monospace';
    const words = 'CLEAR YES';
    const width = ctx.measureText(words).width;
    ctx.fillText(words, (SIZE - width) / 2, 468);

    texture.needsUpdate = true;
    emissive.needsUpdate = true;
  }

  draw({ blink: 0, lookX: 0, lookY: 0, voice: 0, time: 0, blank: 0, refuse: 0, speaking: 0 });

  return {
    texture,
    emissive,
    draw,
    dispose() { texture.dispose(); emissive.dispose(); },
  };
}

export function pageTexture() {
  return canvasTexture(256, 256, ctx => {
    ctx.fillStyle = PAPER;
    ctx.fillRect(0, 0, 256, 256);
    ctx.fillStyle = '#141626';
    ctx.font = 'bold 18px Georgia';
    ctx.fillText('Fine print', 18, 32);
    ctx.fillRect(16, 42, 224, 2);
    ctx.font = '600 13px Georgia';
    for (let i = 0; i < 10; i++) ctx.fillText('The spoken intent is framed as a message.', 18, 68 + i * 16, 220);
  });
}

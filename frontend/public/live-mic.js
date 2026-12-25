// Microphone worklet: device samples to 16 kHz 16-bit PCM, 40 ms at a time.
const OUT_RATE = 16000;
const FRAME = 640;
const REACH = 48; // Samples on either side that one new sample is made of.
const PHASES = 32;

// What a band's bass and cymbals add to a room says nothing about who speaks, so only the pitches of a voice count as loud.
const VOICE = [filter("highpass", 250), filter("lowpass", 3800)];

function filter(kind, pitch) {
  const w = (2 * Math.PI * pitch) / OUT_RATE;
  const cos = Math.cos(w);
  const alpha = Math.sin(w) / Math.SQRT2;
  const edge = kind === "lowpass" ? (1 - cos) / 2 : (1 + cos) / 2;
  const middle = kind === "lowpass" ? 1 - cos : -(1 + cos);
  return [edge, middle, edge, -2 * cos, 1 - alpha].map((one) => one / (1 + alpha));
}

/** Without a proper filter, what is above 8 kHz would come back lower down: cymbals as hiss among the words. */
function kernels(step) {
  const cut = Math.min(7400 / OUT_RATE, 0.46 * step) / step; // In turns for each device sample.
  return Array.from({ length: PHASES }, (_, phase) => {
    const kernel = Float32Array.from({ length: 2 * REACH }, (_, i) => {
      const from = i - REACH + 1 - phase / PHASES;
      const window = 0.42 + 0.5 * Math.cos((Math.PI * from) / REACH) + 0.08 * Math.cos((2 * Math.PI * from) / REACH);
      return Math.abs(from) >= REACH ? 0 : window * (from === 0 ? 2 * cut : Math.sin(2 * Math.PI * cut * from) / (Math.PI * from));
    });
    const sum = kernel.reduce((total, one) => total + one, 0);
    return kernel.map((one) => one / sum);
  });
}

class LiveMic extends AudioWorkletProcessor {
  constructor() {
    super();
    this.step = sampleRate / OUT_RATE;
    this.kernels = kernels(this.step);
    this.at = 0; // Where the next new sample is, counted from the start of the coming block.
    this.past = new Float32Array(2 * REACH + 4096);
    this.frame = new Int16Array(FRAME);
    this.filled = 0;
    this.sum = 0;
    this.kept = VOICE.map(() => [0, 0]);
    this.time = 0; // Seconds, by the microphone's own clock.
  }

  process(inputs, outputs) {
    const channel = inputs[0] && inputs[0][0];
    this.time += (channel || outputs[0][0]).length / sampleRate;
    if (!channel) return true;
    const past = this.past;
    past.copyWithin(0, channel.length, channel.length + 2 * REACH);
    past.set(channel, 2 * REACH);
    for (; this.at < channel.length; this.at += this.step) {
      const whole = Math.floor(this.at);
      const kernel = this.kernels[Math.floor((this.at - whole) * PHASES)];
      let value = 0;
      for (let i = 0; i < kernel.length; i++) value += kernel[i] * past[whole + 1 + i];
      this.take(value);
    }
    this.at -= channel.length;
    return true;
  }

  take(value) {
    const clamped = Math.max(-1, Math.min(1, value));
    this.frame[this.filled++] = clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff;
    let voice = clamped;
    for (let i = 0; i < VOICE.length; i++) {
      const [b0, b1, b2, a1, a2] = VOICE[i];
      const kept = this.kept[i];
      const out = b0 * voice + kept[0];
      kept[0] = b1 * voice - a1 * out + kept[1];
      kept[1] = b2 * voice - a2 * out;
      voice = out;
    }
    this.sum += voice * voice;
    if (this.filled < FRAME) return;
    const level = Math.sqrt(this.sum / FRAME) * 10; // As loud as all of a voice would be at 8.
    this.port.postMessage({ pcm: this.frame.buffer, level, at: this.time }, [this.frame.buffer]);
    this.frame = new Int16Array(FRAME);
    this.filled = 0;
    this.sum = 0;
  }
}

registerProcessor("live-mic", LiveMic);

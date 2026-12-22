// Microphone worklet: device samples to 16 kHz 16-bit PCM, 40 ms at a time.
const OUT_RATE = 16000;
const FRAME = 640;

class LiveMic extends AudioWorkletProcessor {
  constructor() {
    super();
    this.step = sampleRate / OUT_RATE;
    this.at = 0;
    this.frame = new Int16Array(FRAME);
    this.filled = 0;
    this.sum = 0;
    this.last = 0;
  }

  process(inputs) {
    const channel = inputs[0] && inputs[0][0];
    if (!channel) return true;
    while (this.at < channel.length) {
      const end = Math.min(channel.length, Math.floor(this.at + this.step));
      let total = 0;
      let count = 0;
      for (let i = Math.max(0, Math.floor(this.at)); i < end; i++) {
        total += channel[i];
        count++;
      }
      const value = count ? total / count : this.last;
      this.last = value;
      const clamped = Math.max(-1, Math.min(1, value));
      this.frame[this.filled++] = clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff;
      this.sum += clamped * clamped;
      if (this.filled === FRAME) {
        const level = Math.sqrt(this.sum / FRAME) * 8;
        this.port.postMessage({ pcm: this.frame.buffer, level }, [this.frame.buffer]);
        this.frame = new Int16Array(FRAME);
        this.filled = 0;
        this.sum = 0;
      }
      this.at += this.step;
    }
    this.at -= channel.length;
    return true;
  }
}

registerProcessor("live-mic", LiveMic);

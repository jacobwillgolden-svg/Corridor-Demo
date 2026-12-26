// Runs in the page before the page's own code. It stands in for the server and the microphone, so a test decides what the page is told.
(() => {
  // `network`: without it nothing gets through, and a new connection doesn't open. `knows`: whether he still has the call of a page that
  // comes back.
  const desk = (window.desk = { line: null, sent: [], sounds: 0, microphone: "allowed", asked: 0, network: true, knows: true });
  let taken = 0;

  const receive = (data) => desk.line.onmessage({ data });
  desk.says = (messages) => messages.forEach((message) => receive(JSON.stringify(message)));
  desk.speaks = (seconds) => receive(new Int16Array(24000 * seconds).fill(2000).buffer);
  desk.breaks = () => {
    desk.network = false;
    desk.line.readyState = 3;
    desk.line.onclose?.();
  };

  window.WebSocket = class {
    static CONNECTING = 0;
    static OPEN = 1;
    readyState = 0;
    constructor() {
      desk.line = this;
      setTimeout(() => {
        if (!desk.network) return;
        this.readyState = 1;
        this.onopen?.();
      });
    }
    send(data) {
      const message = typeof data === "string" ? JSON.parse(data) : { type: "sound" };
      if (!desk.network) return;
      if (message.type === "ping") return receive('{"type":"pong"}');
      if (message.type === "again") return receive(JSON.stringify(desk.knows ? { type: "line", got: taken } : { type: "gone" }));
      if (message.type !== "start") taken += 1;
      if (message.type === "sound") desk.sounds += 1;
      else desk.sent.push(message);
    }
    close() {
      this.readyState = 3;
    }
  };

  const getUserMedia = async () => {
    desk.asked += 1;
    if (desk.microphone === "asking") await new Promise((answered) => (desk.allow = answered));
    if (desk.microphone === "refused") throw new DOMException("Permission denied", "NotAllowedError");
    const sound = new AudioContext(), microphone = sound.createMediaStreamDestination(), caller = sound.createGain(), hum = sound.createOscillator();
    caller.gain.value = 0;
    desk.talks = (on) => (caller.gain.value = on ? 0.6 : 0);
    hum.connect(caller).connect(microphone);
    hum.start();
    desk.unplugs = () => microphone.stream.getTracks()[0].dispatchEvent(new Event("ended"));
    return microphone.stream;
  };
  Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia }, configurable: true });

  // The scenes take most of a test's time. Without WebGL the page shows its still pictures.
  const getContext = HTMLCanvasElement.prototype.getContext;
  if (!window.draws3D) HTMLCanvasElement.prototype.getContext = function (kind, ...rest) {
    return kind.startsWith("webgl") ? null : getContext.call(this, kind, ...rest);
  };
})();

// Runs in the page before the page's own code. It stands in for the server and the microphone, so a test decides what the page is told.
(() => {
  const desk = (window.desk = { line: null, sent: [], microphone: "allowed" });

  const receive = (data) => desk.line.onmessage({ data });
  desk.says = (messages) => messages.forEach((message) => receive(JSON.stringify(message)));
  desk.speaks = (seconds) => receive(new Int16Array(24000 * seconds).fill(2000).buffer);

  window.WebSocket = class {
    static CONNECTING = 0;
    static OPEN = 1;
    readyState = 0;
    constructor() {
      desk.line = this;
      setTimeout(() => {
        this.readyState = 1;
        this.onopen?.();
      });
    }
    send(data) {
      if (typeof data !== "string") return;
      const message = JSON.parse(data);
      if (message.type === "ping") receive('{"type":"pong"}');
      else desk.sent.push(message);
    }
    close() {
      this.readyState = 3;
    }
  };

  const getUserMedia = async () => {
    if (desk.microphone === "asking") await new Promise((answered) => (desk.allow = answered));
    if (desk.microphone === "refused") throw new DOMException("Permission denied", "NotAllowedError");
    return new AudioContext().createMediaStreamDestination().stream;
  };
  Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia }, configurable: true });

  // The scenes take most of a test's time. Without WebGL the page shows its still pictures.
  const getContext = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function (kind, ...rest) {
    return kind.startsWith("webgl") ? null : getContext.call(this, kind, ...rest);
  };
})();

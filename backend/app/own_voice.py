"""Optional Kokoro speech for automated browser tests, plus shared number pronunciation."""

from __future__ import annotations

import ast
import json
import logging
import re
import sys
import threading
import time
from collections import OrderedDict
from pathlib import Path

from app.config import CALL_VOICE, OWN_VOICE, OWN_VOICE_DIR, OWN_VOICE_SPEED, OWN_VOICE_THREADS

log = logging.getLogger("corridor.voice")

RATE = 24_000
_MAX_RECORDING = 160  # Characters per prerecorded clip.
_KEEP = 300  # Sentences kept in memory, about 30 MB.
_ONE = threading.Lock()  # One sentence at a time: two at once would each take twice as long.
_KEPT_LOCK = threading.Lock()
_kept: OrderedDict[str, bytes] = OrderedDict()
_loaded: tuple | None = None
_broken = False

# The model's own alphabet, in its order (its config.json). Anything else is left out.
_VOCAB = {
    sign: number
    for number, sign in {
        1: ";", 2: ":", 3: ",", 4: ".", 5: "!", 6: "?", 9: "—", 10: "…", 11: '"', 12: "(", 13: ")", 14: "“", 15: "”",
        16: " ", 17: "\u0303", 18: "ʣ", 19: "ʥ", 20: "ʦ", 21: "ʨ", 22: "ᵝ", 23: "\uab67", 24: "A", 25: "I", 31: "O",
        33: "Q", 35: "S", 36: "T", 39: "W", 41: "Y", 42: "ᵊ", 43: "a", 44: "b", 45: "c", 46: "d", 47: "e", 48: "f",
        50: "h", 51: "i", 52: "j", 53: "k", 54: "l", 55: "m", 56: "n", 57: "o", 58: "p", 59: "q", 60: "r", 61: "s",
        62: "t", 63: "u", 64: "v", 65: "w", 66: "x", 67: "y", 68: "z", 69: "ɑ", 70: "ɐ", 71: "ɒ", 72: "æ", 75: "β",
        76: "ɔ", 77: "ɕ", 78: "ç", 80: "ɖ", 81: "ð", 82: "ʤ", 83: "ə", 85: "ɚ", 86: "ɛ", 87: "ɜ", 90: "ɟ", 92: "ɡ",
        99: "ɥ", 101: "ɨ", 102: "ɪ", 103: "ʝ", 110: "ɯ", 111: "ɰ", 112: "ŋ", 113: "ɳ", 114: "ɲ", 115: "ɴ", 116: "ø",
        118: "ɸ", 119: "θ", 120: "œ", 123: "ɹ", 125: "ɾ", 126: "ɻ", 128: "ʁ", 129: "ɽ", 130: "ʂ", 131: "ʃ", 132: "ʈ",
        133: "ʧ", 135: "ʊ", 136: "ʋ", 138: "ʌ", 139: "ɣ", 140: "ɤ", 142: "χ", 143: "ʎ", 147: "ʒ", 148: "ʔ", 156: "ˈ",
        157: "ˌ", 158: "ː", 162: "ʰ", 164: "ʲ", 169: "↓", 171: "→", 172: "↗", 173: "↘", 177: "ᵻ",
    }.items()
}  # fmt: skip

# From espeak's signs to the ones the model learned English with.
_SIGNS = (
    ("ʔˌn\u0329", "tn"), ("ʔn\u0329", "tn"), ("ʔn", "tn"), ("a^ɪ", "I"), ("a^ʊ", "W"), ("d^ʒ", "ʤ"), ("e^ɪ", "A"),
    ("t^ʃ", "ʧ"), ("ɔ^ɪ", "Y"), ("ə^l", "ᵊl"), ("o^ʊ", "O"), ("ʔ", "t"), ("ɚ", "əɹ"), ("ɬ", "l"), ("ɐ", "ə"),
    ("r", "ɹ"), ("x", "k"), ("ç", "k"), ("e", "A"), ("ɜːɹ", "ɜɹ"), ("ɜː", "ɜɹ"), ("ɪə", "iə"), ("ɹɹ", "ɹ"), ("ː", ""), ("^", ""),
)  # fmt: skip

# Words espeak gets wrong, in the model's signs: what it says, and what people say.
_MENDED = (
    (re.compile("ˌ?iθəɹˈiəm"), "ɪθˈɪɹiəm"),  # Ethereum: it came out as "ether-reum".
    (re.compile("nˈɛɹə\\b"), "nˈIɹə"),  # Naira, as in "nye-ra".
)


_SMALL = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
    "eighteen nineteen"
).split()
_TENS = "zero ten twenty thirty forty fifty sixty seventy eighty ninety".split()


def _words(number: int) -> str:
    if number < 20:
        return _SMALL[number]
    if number < 100:
        return _TENS[number // 10] + (f" {_SMALL[number % 10]}" if number % 10 else "")
    for size, name in ((10**9, "billion"), (10**6, "million"), (1000, "thousand"), (100, "hundred")):
        if number >= size:
            rest = number % size
            return f"{_words(number // size)} {name}" + (f" {_words(rest)}" if rest else "")
    return str(number)


def _number(match: re.Match[str]) -> str:
    whole, part = match.group(1).replace(",", ""), match.group(2) or ""
    if len(whole) > 12 or len(whole) > 1 and whole[0] == "0":
        return " ".join(_SMALL[int(digit)] for digit in whole + part)
    return _words(int(whole)) + (" point " + " ".join(_SMALL[int(digit)] for digit in part) if part else "")


def _money(match: re.Match[str]) -> str:
    whole, cents = int(match.group(1).replace(",", "")), int((match.group(2) or "").ljust(2, "0")[:2])
    said = [f"{_words(whole)} dollar{'' if whole == 1 else 's'}"] if whole or not cents else []
    if cents:
        said.append(f"{_words(cents)} cent{'' if cents == 1 else 's'}")
    return " and ".join(said)


def in_words(text: str) -> str:
    """Every figure as words: "$2.40" is two dollars and forty cents, and PAY-24018 is said by digit. For Gemini's voice
    too, which once read a fee of "$0.25" as 25 dollars."""
    text = re.sub(r"\$\s?(\d(?:[\d,]*\d)?)(?:\.(\d+))?", _money, text)
    text = re.sub(r"\b(?:payment )?PAY[- ]?(\d+)\b", lambda m: f"payment {' '.join(m.group(1))}", text, flags=re.IGNORECASE)
    text = re.sub(r"\bCUST[- ]?(\d+)\b", lambda m: f"customer {' '.join(m.group(1))}", text)
    return re.sub(r"(\d(?:[\d,]*\d)?)(?:\.(\d+))?", _number, text)


def as_said(text: str) -> str:
    """The words for what's written short, and the ones espeak would get wrong."""
    text = in_words(text.replace("•", " "))
    text = re.sub(r"\bACH\b", "A C H", text)
    text = re.sub(r"\bUSD([CT])\b", r"U S D \1", text)  # As one word it comes out as "usdk".
    text = re.sub(r"\bto read\b", "to reed", text)
    text = re.sub(r"\b(it's|it is|it all|all|be) read back\b", r"\1 red back", text)
    return " ".join(text.split())


def _load() -> tuple:
    global _loaded, _broken
    if _loaded:
        return _loaded
    if not there():
        raise RuntimeError("the voice on this server isn't there")
    try:
        import espeakng_loader
        import numpy
        import onnxruntime
        from phonemizer.backend import EspeakBackend
        from phonemizer.backend.espeak.wrapper import EspeakWrapper

        EspeakWrapper.set_library(espeakng_loader.get_library_path())
        EspeakWrapper.set_data_path(espeakng_loader.get_data_path())
        espeak = EspeakBackend("en-us", preserve_punctuation=True, with_stress=True, tie="^")
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = OWN_VOICE_THREADS
        options.inter_op_num_threads = 1
        model = onnxruntime.InferenceSession(
            str(OWN_VOICE_DIR / "kokoro.onnx"), options, providers=["CPUExecutionProvider"]
        )
        styles = numpy.load(OWN_VOICE_DIR / "voices.bin")[OWN_VOICE]
    except Exception as exc:
        _broken = True
        log.warning("no voice on this server: %s", type(exc).__name__)
        raise RuntimeError("the voice on this server isn't there") from exc
    _loaded = (numpy, espeak, model, styles)
    return _loaded


def signs(text: str) -> str:
    """How a line is pronounced, in the model's alphabet."""
    _, espeak, _, _ = _load()
    said = espeak.phonemize([as_said(text)], strip=True)[0]
    for old, new in _SIGNS:
        said = said.replace(old, new)
    for wrong, right in _MENDED:
        said = wrong.sub(right, said)
    said = re.sub(r"(\S)\u0329", r"ᵊ\1", said)
    return "".join(sign for sign in said if sign in _VOCAB).strip()


def _make(text: str) -> bytes:
    numpy, _, model, styles = _load()
    tokens = [_VOCAB[sign] for sign in signs(text)][:508]
    if not tokens:
        return b""
    names = [given.name for given in model.get_inputs()]
    given = {
        names[0]: numpy.array([[0, *tokens, 0]], dtype=numpy.int64),
        names[1]: numpy.array(styles[len(tokens)], dtype=numpy.float32).reshape(1, -1),
        names[2]: numpy.array([OWN_VOICE_SPEED], dtype=numpy.float32),
    }
    sound = numpy.asarray(model.run(None, given)[0], dtype=numpy.float32).reshape(-1)
    loud = numpy.flatnonzero(numpy.abs(sound) > 0.01)
    if not len(loud):
        raise RuntimeError("the voice made no sound")
    sound = sound[max(0, loud[0] - RATE // 50) : loud[-1] + RATE // 8]  # Its own silence, cut to a breath.
    sound = sound * min(4.0, 0.7 / float(numpy.abs(sound).max()))
    pause = numpy.zeros(RATE // 7 if text[-1] in ".?!" else 0, dtype=numpy.float32)
    return (numpy.concatenate([sound, pause]) * 32767).astype("<i2").tobytes()


def _recorded() -> dict[str, Path]:
    folder = OWN_VOICE_DIR / "said"
    try:
        kept = json.loads((folder / "lines.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if kept.get("voice") != OWN_VOICE:
        return {}
    return {line: folder / name for line, name in kept["lines"].items() if (folder / name).exists()}


RECORDED = _recorded() if CALL_VOICE == "kokoro" else {}


def say(text: str) -> bytes:
    """One sentence as 24 kHz PCM. Raises when this server has no voice."""
    line = " ".join((text or "").split())
    if not line:
        return b""
    if line in RECORDED:
        return RECORDED[line].read_bytes()
    with _KEPT_LOCK:
        if line in _kept:
            _kept.move_to_end(line)
            return _kept[line]
    with _ONE:
        pcm = _make(line)
    with _KEPT_LOCK:
        _kept[line] = pcm
        while len(_kept) > _KEEP:
            _kept.popitem(last=False)
    return pcm


def there() -> bool:
    return not _broken and (OWN_VOICE_DIR / "kokoro.onnx").exists()


def _recording_parts(sentence: str) -> list[str]:
    """Use the same breaks when recording and playing a long list of destinations."""
    clips = []
    while len(sentence) > _MAX_RECORDING:
        cut = sentence.rfind(", ", 0, _MAX_RECORDING + 1) + 1
        if not cut:
            break
        clips.append(sentence[:cut])
        sentence = sentence[cut + 1:]
    return [*clips, sentence]


def parts(sentence: str) -> list[str]:
    """Play recorded clips when available, or start a long sentence while the rest is made."""
    if len(sentence) < 80 or sentence in RECORDED or not there():
        return [sentence]
    if len(sentence) > _MAX_RECORDING:
        clips = _recording_parts(sentence)
        if all(clip in RECORDED for clip in clips):
            return clips
    comma = re.search(r"(?<=.{40}),\s(?=.{25})", sentence)
    return [sentence[: comma.start() + 1], sentence[comma.end() :]] if comma else [sentence]


def warm_up() -> None:
    """The model is read from disk before the first call, not during it."""
    if not there():
        return
    try:
        with _ONE:
            _make("Payments desk.")
    except Exception as exc:
        log.warning("the voice on this server isn't ready: %s", type(exc).__name__)


_SAID_OFTEN = (
    "Thank you.",
    "To send 250 dollars to Panama, the fee is $2.40, and it takes about 12 minutes.",
    "Please confirm: send $250 to Maria Gonzalez in Panama, the fee is $2.40, and they receive 250 balboas.",
    *(f"The transfer is sent and should arrive in about {minutes} minutes." for minutes in (2, 4, 12, 15, 18, 25, 30)),
    "Please confirm: swap $250 for 0.0025 bitcoin, and the fee is $1.25.",
    "Please confirm: send 0.0025 bitcoin, worth $250, to Maria Gonzalez's saved bitcoin address on the Bitcoin network.",
    "The fee is $2.10, and it can't be called back.",
    "Shall I swap it?",
    "You have $8,000, 2,000 USDT, 1,500 USDC, 0.04 bitcoin and 1.2 ether.",
    "It's the local payout partner, and it keeps its promise 99 times in 100.",
    "It's the direct swap, and it keeps its promise 99 times in 100.",
    "It's the Bitcoin network, the only network bitcoin goes on here, and it keeps its promise 99 times in 100.",
    "It's the Arbitrum network, and it keeps its promise 99 times in 100.",
    "It's the Tron network, and it keeps its promise 99 times in 100.",
    "It's the Solana network, and it keeps its promise 99 times in 100.",
    "The cheapest is the budget sender at $1.20, but it manages that only 91 times in 100.",
    "Payment PAY-24018 is in transit.",
    "Payment PAY-24019 is delivered.",
)


def fixed_lines() -> list[str]:
    """Every sentence the script says word for word, and the ones on the way through a first call."""
    from app import coin_script, coins, config, explainers, guard, script

    texts = [value for module in (config, script, coin_script) for name, value in vars(module).items() if name.isupper() and isinstance(value, str)]
    texts += [coins.price_line(coin) for coin in coins.NAMES] + [passage.line for passage in explainers.PASSAGES]
    for call in ast.walk(ast.parse(Path(script.__file__).read_text(encoding="utf-8"))):
        if isinstance(call, ast.Call) and getattr(call.func, "id", "") == "say":
            texts += [word.value for word in ast.walk(call) if isinstance(word, ast.Constant) and isinstance(word.value, str)]
    texts = [text for text in texts if re.fullmatch(r"[A-Z][^_{}\\]*[.?]", text)]
    sentences = (line for text in [*texts, guard.FIXED_LINE, *_SAID_OFTEN] for line in guard.sentences(text))
    return list(dict.fromkeys(clip for line in sentences for clip in _recording_parts(line)))


def record(folder: Path) -> None:
    lines = fixed_lines()
    folder.mkdir(parents=True, exist_ok=True)
    known, started = {}, time.monotonic()
    for number, line in enumerate(lines, 1):
        known[line] = f"{number:03d}.pcm"
        (folder / known[line]).write_bytes(_make(line))
    kept = json.dumps({"voice": OWN_VOICE, "lines": known}, indent=1, ensure_ascii=False)
    (folder / "lines.json").write_text(kept, encoding="utf-8")
    print(len(lines), "lines in", round(time.monotonic() - started), "seconds")


if __name__ == "__main__":
    record(Path(sys.argv[1]))

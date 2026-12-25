"""Makes the made-up calls: who speaks, what is going on around them, and how loud it is.

    python evals/loud-room/make_calls.py <sounds.json> <folder> [--set test|tune] [--voices 10]

`sounds.json` says where the recordings are. README.md lists the ones we used, all free to use. None of them is in this repo.
Everything becomes 48 kHz floats, set to the same loudness as an ear weighs it (A-weighted), so that "0 dB" means that the
music is as loud at the microphone as the caller is.
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import numpy as np
import soundfile
from scipy import signal

RATE = 48_000
LOUD = 10 ** (-26 / 20)  # Of somebody who speaks into a phone.
STRENGTHS = [10, 5, 0]  # Decibels the caller is above the noise.
ROOMS = ["song", "music", "crowd", "traffic", "talker"]
# Echo of the clerk in the microphone, in how much of him comes back, and how late.
DEVICES = {"headset": (0.02, 0.03, 0.0), "earbuds": (0.01, 0.25, 0.22), "loudspeaker": (0.4, 0.06, 0.0)}


def a_weighting() -> np.ndarray:
    poles = 2 * np.pi * np.array([20.598997, 20.598997, 107.65265, 737.86223, 12194.217, 12194.217])
    top = (2 * np.pi * 12194.217) ** 2 * 10 ** (1.9997 / 20)
    return signal.zpk2sos(*signal.bilinear_zpk(np.zeros(4), -poles, top, RATE))


WEIGHTS = a_weighting()
LOW_CUT = signal.butter(2, 90, "highpass", fs=RATE, output="sos")  # No phone's microphone takes the lowest notes.


def frames(sound: np.ndarray, seconds: float = 0.02) -> np.ndarray:
    size = int(seconds * RATE)
    whole = sound[: len(sound) // size * size].reshape(-1, size)
    return np.sqrt(np.mean(whole**2, axis=1) + 1e-12)


def loudness(sound: np.ndarray, spoken: bool) -> float:
    """Of speech only while there is some: a pause makes nobody quieter."""
    levels = frames(signal.sosfilt(WEIGHTS, sound))
    if spoken:
        levels = levels[levels > levels.max() * 10 ** (-30 / 20)]
    return float(np.sqrt(np.mean(levels**2)))


def load(path: str, start: float = 0.0, seconds: float | None = None) -> np.ndarray:
    with soundfile.SoundFile(path) as file:
        file.seek(int(start * file.samplerate))
        found = file.read(-1 if seconds is None else int(seconds * file.samplerate), dtype="float32", always_2d=True).mean(axis=1)
        rate = file.samplerate
    if rate == RATE:
        return found
    shared = np.gcd(rate, RATE)
    return signal.resample_poly(found, RATE // shared, rate // shared).astype(np.float32)


def spoken(path: str) -> np.ndarray:
    """One line, from its first sound to its last."""
    sound = signal.sosfilt(LOW_CUT, load(path)).astype(np.float32)
    levels = frames(sound, 0.01)
    loud = np.flatnonzero(levels > levels.max() * 10 ** (-32 / 20))
    sound = sound[max(0, loud[0] - 1) * 480 : (loud[-1] + 2) * 480]
    return (sound * (LOUD / loudness(sound, spoken=True))).astype(np.float32)


def far_away(sound: np.ndarray, seed: int, seconds: float = 0.6) -> np.ndarray:
    """From loudspeakers across a room, or a table away."""
    rng = np.random.default_rng(seed)
    time = np.arange(int(seconds * RATE)) / RATE
    room = rng.standard_normal(len(time)) * 10 ** (-3 * time / seconds) * 0.02
    room[0] = 0.6
    room[int(0.011 * RATE)], room[int(0.017 * RATE)], room[int(0.029 * RATE)] = 0.35, -0.28, 0.2
    return signal.fftconvolve(sound, room)[: len(sound)].astype(np.float32)


def around(parts: list[list], seed: int, speakers: bool) -> np.ndarray:
    """What is going on around the caller, a minute or two of it, played over and over."""
    sound = np.concatenate([load(path, start, seconds) for path, start, seconds in parts])
    if speakers:  # A sound system has more bass than a record.
        bass = signal.butter(2, 120, "lowpass", fs=RATE, output="sos")
        sound = sound + 1.5 * signal.sosfilt(bass, sound)
    sound = signal.sosfilt(LOW_CUT, far_away(sound, seed)) if speakers else signal.sosfilt(LOW_CUT, sound)
    fade = int(0.05 * RATE)
    sound[:fade] *= np.linspace(0, 1, fade)
    sound[-fade:] *= np.linspace(1, 0, fade)
    return (sound * (LOUD / loudness(sound, spoken=False))).astype(np.float32)


def exchanges(kinds: list[str], lines: dict, voice_files: dict[str, str], dice: random.Random, over: bool) -> list[dict]:
    """Who's calling, what to send, a short answer, the yes or the no, and a line with a pause in it."""

    def one(kind: str) -> dict:
        name = dice.choice([name for name, line in lines.items() if line["kind"] == kind])
        return {"kind": kind, "name": name, "parts": [{"file": voice_files[name], "after": 0.0}]}

    found = [
        {"clerk": "id", "line": one("id")},
        {"clerk": "send", "line": one("send")},
        {"clerk": (short := dice.choice(["amount", "name"])), "line": one(short)},
    ]
    answer = one(dice.choice(kinds))
    asks = "no" if answer["kind"] == "no" else "yes"
    found.append({"clerk": asks, "line": answer})
    half = {"kind": "pause", "name": "half", "parts": [{"file": voice_files["half1"], "after": 0.0}, {"file": voice_files["half2"], "after": 0.45}]}
    found.append({"clerk": "send", "line": half})
    if over:  # The caller talks over his read-back.
        stop = {"kind": "over", "name": "no2", "parts": [{"file": voice_files["no2"], "after": 0.0}]}
        found.insert(3, {"clerk": "yes", "line": stop, "over": round(dice.uniform(2.0, 3.5), 2)})
    for exchange in found:
        exchange["wait"] = round(dice.uniform(0.35, 1.2), 2)
    return found


def main() -> None:
    ask = argparse.ArgumentParser()
    ask.add_argument("sounds")
    ask.add_argument("folder")
    ask.add_argument("--set", default="test", choices=["test", "tune"])
    ask.add_argument("--voices", type=int, default=99)
    ask.add_argument("--strengths", default="")
    ask.add_argument("--rooms", default="")
    ask.add_argument("--gain", action="store_true", help="the phone turns the microphone up and down by itself")
    given = ask.parse_args()
    sounds = json.loads(Path(given.sounds).read_text(encoding="utf-8"))
    folder = Path(given.folder)
    (folder / "clerk").mkdir(parents=True, exist_ok=True)

    def write(name: str, make) -> str:
        path = folder / f"{name}.f32"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            make().tofile(path)
        return f"{name}.f32"

    for name, path in sounds["clerk"].items():
        write(f"clerk/{name}", lambda path=path: spoken(path))
    lines = {name: {"kind": kind, "text": text, "numbers": numbers, "words": words} for name, (kind, text, numbers, words) in sounds["lines"].items()}
    chosen = sounds[given.set]
    voices = {
        voice: {name: write(f"voices/{voice}/{name}", lambda path=path: spoken(path)) for name, path in files.items()}
        for voice, files in list(chosen["voices"].items())[: given.voices]
    }
    rooms: dict[str, list[str]] = {}
    for room, takes in chosen["rooms"].items():
        for number, take in enumerate(takes):
            name = f"rooms/{given.set}-{room}-{number}"
            rooms.setdefault(room, []).append(write(name, lambda: around(take, number, speakers=room in ("song", "music", "talker"))))

    strengths = [int(one) for one in given.strengths.split(",") if one] or STRENGTHS
    calls = []
    for number, (voice, files) in enumerate(voices.items()):
        # Everybody calls once from a quiet room, once in a low voice, and then from each noisy one.
        plan = [("quiet", None, 1.0), ("low voice", None, 0.08)]
        plan += [(room, strength, 1.0) for room in (given.rooms.split(",") if given.rooms else ROOMS) for strength in strengths]
        for at, (room, strength, loud) in enumerate(plan):
            dice = random.Random(f"{voice} {room} {strength}")
            takes = rooms.get(room)
            noise = takes[(number + at) % len(takes)] if takes else None
            device = list(DEVICES)[(number + at) % len(DEVICES)]
            echo, late, says = DEVICES[device]
            calls.append({
                "id": f"{voice}-{room.replace(' ', '-')}-{strength if strength is not None else 'x'}", "voice": voice, "room": room, "strength": strength,
                "device": device, "loud": loud, "noise": noise, "noiseFrom": dice.randrange(0, 60 * RATE),
                "noiseLoud": 0 if strength is None else loud * 10 ** (-strength / 20), "echo": echo, "echoLate": late, "late": says, "gain": given.gain,
                "exchanges": exchanges(["yes", "yes", "no", "back"], lines, files, dice, over=(number + at) % 3 == 0),
            })
    random.Random(1).shuffle(calls)  # So that every part of them is as long as the others.
    (folder / "calls.json").write_text(json.dumps(calls), encoding="utf-8")
    (folder / "lines.json").write_text(json.dumps(lines), encoding="utf-8")
    print(f"{len(calls)} calls with {sum(len(call['exchanges']) for call in calls)} lines in {len(voices)} voices")


if __name__ == "__main__":
    main()

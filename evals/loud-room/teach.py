"""Teaches the page's second network which of the voices is the one close to the microphone.

    python evals/loud-room/teach.py sing sung <files of speech>                    # Speech on the notes of a scale. Needs pyworld.
    python evals/loud-room/teach.py scenes teach.json scenes --count 1872          # Then "--check scenes-check --count 360": other voices.
    for part in 1 2 3 4; do PART=$part/4 node evals/loud-room/about.ts scenes & done; wait
    python evals/loud-room/teach.py learn scenes scenes-check closest.npz          # Needs jax and optax.
    python evals/loud-room/pack.py closest closest.npz frontend/src/listen/closest.bin

A scene is 40 seconds of a call: a caller close to the microphone, a clerk who talks and is talked over, and around them a song, a band,
a crowd, traffic or other talkers, now and then none. `teach.json` lists the recordings, as {"say": {"<speaker>": [files]}, "word": [files],
"sing": [files], "music": [files], "song": [files], "crowd": [files], "noise": [files], "talker": [files]}. README.md says which ones we took,
and how much of what is on the page comes from this version.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import soundfile
from scipy.signal import butter, oaconvolve, resample_poly, sosfilt

RATE = 16_000
CHUNK = 512
SECONDS = 40
CHECKED = 6  # Every sixth speaker is kept for checking.
AROUND = {"music": 0.19, "song": 0.12, "sing": 0.22, "crowd": 0.12, "noise": 0.08, "talker": 0.20, "none": 0.07}
VOICE = np.vstack([butter(2, 250, "highpass", fs=RATE, output="sos"), butter(2, 3800, "lowpass", fs=RATE, output="sos")])
SPOKEN = ("say", "word", "sing")
HIS_WINDOW = 683  # What the page's meter on his voice looks at: 2048 samples at 48 kHz.
NOBODY, CALLER, LEFT_OUT = 0, 1, 2


def by(decibels: float) -> float:
    return 10 ** (decibels / 20)


def levels(sound: np.ndarray, size: int = 320) -> np.ndarray:
    return np.sqrt((sound[: len(sound) // size * size].reshape(-1, size) ** 2).mean(axis=1) + 1e-12)


def loudness(sound: np.ndarray, spoken: bool) -> float:
    """In the band of a voice. Of somebody who speaks, without the pauses."""
    found = levels(sosfilt(VOICE, sound))
    if spoken:
        found = found[found > found.max() * 0.03]
    return float(np.sqrt((found**2).mean())) + 1e-7


def read(path: str, most_seconds: float) -> np.ndarray:
    with soundfile.SoundFile(path) as file:
        sound, rate = file.read(int(most_seconds * file.samplerate), dtype="float32", always_2d=True).mean(axis=1), file.samplerate
    shared = np.gcd(rate, RATE)
    return resample_poly(sound, RATE // shared, rate // shared).astype(np.float32)


class Sounds:
    """The recordings, all equally loud, and speech without the silence at both ends."""

    def __init__(self, listed: dict, check: bool) -> None:
        speakers = sorted(listed["say"])
        self.say = {who: listed["say"][who] for at, who in enumerate(speakers) if (at % CHECKED == 0) is check}
        # Each of the others that speaks or sings is only in one of the two as well.
        self.files = {kind: [file for at, file in enumerate(files) if kind not in SPOKEN or (at % CHECKED == 0) is check] for kind, files in listed.items() if kind != "say"}
        self.made: dict[str, np.ndarray] = {}

    def get(self, path: str, spoken: bool = True) -> np.ndarray:
        if path not in self.made:
            sound = read(path, most_seconds=7 if spoken else 90)
            if spoken:
                loud = levels(sound, 160)
                there = np.flatnonzero(loud > loud.max() * by(-33))
                sound = sound[max(0, there[0] - 1) * 160 : (there[-1] + 2) * 160]
            self.made[path] = sound * (0.05 / loudness(sound, spoken))
        return self.made[path]


class Scene:
    def __init__(self, sounds: Sounds, seed: int) -> None:
        self.sounds, self.dice = sounds, np.random.default_rng(seed)
        self.size = SECONDS * RATE

    def one_of(self, some: list):
        return some[self.dice.integers(len(some))]

    def room(self, sound: np.ndarray, lasts: tuple[float, float], direct: tuple[float, float]) -> np.ndarray:
        """`lasts`: seconds until its echo is gone. `direct`: how far the way straight to the microphone is above the echo, in dB. Close to
        the microphone a voice is dry. From across a room, or out of a loudspeaker, it echoes."""
        dice = self.dice
        seconds, above = dice.uniform(*lasts), dice.uniform(*direct)
        time = np.arange(max(200, int(seconds * RATE))) / RATE
        echo = dice.standard_normal(len(time)) * 10 ** (-3 * time / seconds)
        echo[: int(dice.uniform(0.002, 0.012) * RATE)] = 0
        first = np.zeros(len(time))
        first[0] = 1
        for _ in range(4):
            first[int(dice.uniform(0.002, 0.03) * RATE)] += dice.uniform(-0.4, 0.4)
        way = first / np.sqrt((first**2).sum()) * by(above) + echo / np.sqrt((echo**2).sum())
        return oaconvolve(sound, way)[: len(sound)].astype(np.float32)

    def near(self, sound: np.ndarray) -> np.ndarray:
        return self.room(sound, (0.12, 0.45), (8, 28))

    def far(self, sound: np.ndarray) -> np.ndarray:
        return self.room(sound, (0.25, 1.1), (-8, 4))

    def tone(self, sound: np.ndarray) -> np.ndarray:
        """No two microphones and loudspeakers sound alike."""
        low = butter(1, self.dice.uniform(150, 600), "lowpass", fs=RATE, output="sos")
        high = butter(1, self.dice.uniform(1500, 4500), "highpass", fs=RATE, output="sos")
        return (sound + self.dice.uniform(-0.6, 1.0) * sosfilt(low, sound) + self.dice.uniform(-0.7, 1.2) * sosfilt(high, sound)).astype(np.float32)

    def one_after_the_other(self, files: list[str]) -> np.ndarray:
        out = np.zeros(self.size, np.float32)
        at = -int(self.dice.uniform(0, 3) * RATE)
        while at < self.size:
            sound = self.sounds.get(self.one_of(files))
            first, last = max(0, at), min(self.size, at + len(sound))
            if last > first:
                out[first:last] += sound[first - at : last - at]
            at += len(sound) + int(self.dice.exponential(0.6) * RATE)
        return out

    def over_and_over(self, path: str) -> np.ndarray:
        sound = self.sounds.get(path, spoken=False)
        return np.resize(np.roll(sound, -int(self.dice.integers(len(sound)))), self.size).astype(np.float32)

    def talkers(self, caller: str) -> np.ndarray:
        sound = np.zeros(self.size, np.float32)
        others = [who for who in self.sounds.say if who != caller]
        for _ in range(self.dice.choice([1, 1, 1, 2, 3])):
            said = self.one_after_the_other(self.sounds.say[self.one_of(others)])
            sound += self.room(said, (0.2, 1.0), (-6, 8)) * by(self.dice.uniform(-6, 0))
        return sound

    def around(self, caller: str) -> np.ndarray | None:
        dice, files = self.dice, self.sounds.files
        kind = dice.choice(list(AROUND), p=list(AROUND.values()))
        if kind == "none":
            return None
        if kind in ("music", "song"):
            sound = self.over_and_over(self.one_of(files[kind]))
            if kind == "song":  # There were few songs, so they are played higher and lower too.
                sound = np.interp(np.arange(self.size) * 2 ** (dice.uniform(-3, 3) / 12) % (self.size - 1), np.arange(self.size), sound).astype(np.float32)
            sound = self.tone(self.far(sound) if dice.random() < 0.75 else sound)
        elif kind == "sing":  # Speech whose pitch was put on the notes of a scale, over a band.
            sung, band = self.one_after_the_other(files["sing"]), self.over_and_over(self.one_of(files["music"]))
            band *= loudness(sung, True) / loudness(band, False) * by(dice.uniform(-14, 4))
            sound = self.tone(self.far(sung + band) if dice.random() < 0.8 else self.near(sung + band))
        elif kind == "talker":
            sound = self.over_and_over(self.one_of(files["talker"])) if files.get("talker") and dice.random() < 0.2 else self.talkers(caller)
        else:
            sound = self.over_and_over(self.one_of(files[kind]))
            if kind == "crowd" and dice.random() < 0.4:
                sound = sound + self.talkers(caller) * by(dice.uniform(-20, -4))
        return sound / loudness(sound, spoken=kind == "talker") * 0.05

    def strength(self) -> np.ndarray:
        """How loud what is around them is, against the caller: it may begin or end in the middle, or have been quieter before."""
        dice, out = self.dice, np.ones(self.size + 3199, np.float32)
        change = dice.random()
        if change < 0.12:
            out[: int(dice.uniform(4, 18) * RATE)] = 0.02
        elif change < 0.2:
            out[int(dice.uniform(12, 30) * RATE) :] = 0.02
        elif change < 0.35:
            out[: int(dice.uniform(6, 28) * RATE)] = by(-dice.uniform(4, 12))
        return np.convolve(out, np.ones(3200) / 3200, "valid").astype(np.float32)

    def said(self, me: str, him: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """The caller's lines, the clerk's, and for each 32 ms whether the caller speaks."""
        dice, say = self.dice, self.sounds.say
        near, clerk = np.zeros(self.size, np.float32), np.zeros(self.size, np.float32)
        speaks = np.zeros(self.size // CHUNK, np.uint8)
        silent, talks = dice.random() < 0.08, dice.random() < 0.85
        at, end = int(dice.uniform(0.5, 3) * RATE), self.size - 2 * RATE
        while at < end:
            if talks and dice.random() < 0.8:  # He says something first, and one time in three the caller talks over him.
                parts = [part for _ in range(dice.choice([1, 1, 2, 3])) for part in (self.sounds.get(self.one_of(say[him])), np.zeros(int(dice.uniform(0.1, 0.4) * RATE), np.float32))]
                line = np.concatenate(parts)
                clerk[at : at + len(line)] += (line / loudness(line, True) * 0.09)[: self.size - at]
                over = at + len(line)
                at = int(at + dice.uniform(0.25, 0.9) * len(line)) if dice.random() < 0.33 else over + int((0.1 + dice.exponential(0.7)) * RATE)
                if at >= end:
                    break
                if at < over and dice.random() < 0.6:
                    clerk[at + int(dice.uniform(0.15, 0.6) * RATE) : over] = 0  # He stops.
            if silent or dice.random() < 0.1:
                at += int(dice.uniform(1, 4) * RATE)
                continue
            line = self.sounds.get(self.one_of(self.sounds.files["word"]) if dice.random() < 0.35 else self.one_of(say[me]))
            if dice.random() < 0.2 and len(line) < 3 * RATE:  # A pause in the middle.
                line = np.concatenate([line, np.zeros(int(dice.uniform(0.2, 0.5) * RATE), np.float32), self.sounds.get(self.one_of(say[me]))])
            if at + len(line) > end:
                break
            line = line * by(dice.uniform(-3, 3))
            near[at : at + len(line)] += line
            parts = levels(line, 160)
            there = np.flatnonzero(parts > parts.max() * 0.035)
            for first, then in zip(there, [*there[1:], there[-1]]):  # A gap of less than 0.2 s belongs to the word.
                for part in range(first, then if then - first < 20 else first + 1) or [first]:
                    speaks[min(len(speaks) - 1, (at + part * 160 + 80) // CHUNK)] = CALLER
            at += len(line) + int(dice.uniform(0.9, 4) * RATE)
        return near, clerk, speaks

    def make(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """What the microphone takes, for each 32 ms of it whether the caller speaks, and how loud the clerk is, as the page knows it."""
        dice = self.dice
        me, him = dice.choice(sorted(self.sounds.say), 2, replace=False)
        loud = by(dice.uniform(-14, 6)) if dice.random() < 0.75 else by(dice.uniform(-32, -12))
        near, clerk, speaks = self.said(me, him)
        near = self.tone(self.near(near))
        near *= 0.05 * loud / (loudness(near, True) if speaks.any() else 1)
        rest = dice.standard_normal(self.size).astype(np.float32) * by(dice.uniform(-82, -62) if loud < 0.2 else dice.uniform(-80, -58))
        if (around := self.around(me)) is not None:
            below = dice.uniform(-3, 15)
            rest += around * self.strength() * by(-below) * loud
            if dice.random() < 0.25 and (more := self.around(me)) is not None:
                rest += more * by(-below - dice.uniform(4, 15)) * loud
        # He comes back out of a phone's loudspeaker, a little or a lot, soon or late.
        back = by(dice.uniform(-60, -34)) if dice.random() < 0.45 else by(dice.uniform(-34, -3))
        late = int((dice.uniform(0.01, 0.08) if dice.random() < 0.7 else dice.uniform(0.1, 0.35)) * RATE)
        speaker = sosfilt(butter(2, [dice.uniform(150, 500), dice.uniform(3000, 7000)], "bandpass", fs=RATE, output="sos"), clerk).astype(np.float32)
        echo = (self.far(speaker) if dice.random() < 0.2 else self.near(speaker)) * back
        echo = np.concatenate([np.zeros(late, np.float32), echo])[: self.size]
        sound = near + rest + echo
        if dice.random() < 0.3:
            sound = cleaned(sound, dice)
        if dice.random() < 0.12:  # A headset on an old line.
            sound = sosfilt(butter(4, [280, 3400], "bandpass", fs=RATE, output="sos"), sound).astype(np.float32)
        if dice.random() < 0.45:
            sound = turned_up(sound, dice)

        for edge in np.flatnonzero(np.diff((speaks == CALLER).astype(int), prepend=0)):
            speaks[max(0, edge - 1) : edge + 1] = LEFT_OUT
        # Where only he is heard, nothing is taught: how loud he is decides there (over-him.ts), and not this network.
        power = lambda some: (sosfilt(VOICE, some)[: len(speaks) * CHUNK].reshape(-1, CHUNK) ** 2).mean(axis=1)  # noqa: E731
        his, others = power(echo), np.convolve(power(rest), np.ones(9) / 9, "same")
        his = np.maximum(his, np.concatenate([[0], his[:-1]]))
        speaks[(speaks == NOBODY) & (his > 0.1 * others) & (his > 1e-9)] = LEFT_OUT

        heard = np.concatenate([np.zeros(HIS_WINDOW, np.float32), clerk])
        ends = [(chunk + 1) * CHUNK for chunk in range(len(speaks))]
        loudest = np.array([min(1.0, 4 * np.sqrt((heard[end : end + HIS_WINDOW] ** 2).mean())) for end in ends], np.float32)
        return (np.clip(sound, -1, 1) * 32767).astype(np.int16), speaks, loudest


def cleaned(sound: np.ndarray, dice: np.random.Generator) -> np.ndarray:
    """Something like a phone's own noise suppression: what stays the same in a pitch is taken down."""
    size, hop = 512, 128
    window = np.hanning(size + 1)[:size]
    padded = np.pad(sound, (size, size))
    count = (len(padded) - size) // hop
    pitches = np.fft.rfft(np.lib.stride_tricks.sliding_window_view(padded, size)[::hop][:count] * window)
    power, gains = np.abs(pitches) ** 2, np.empty(pitches.shape)
    noise, gain = power[:40].mean(axis=0), np.ones(pitches.shape[1])
    least, grows = by(-dice.uniform(8, 20)), dice.uniform(1.004, 1.03)
    for at in range(count):
        noise = np.minimum(noise * grows, 0.8 * noise + 0.2 * power[at])
        gain = 0.6 * gain + 0.4 * np.maximum(least, 1 - dice.uniform(1.5, 2.5) * noise / (power[at] + 1e-9))
        gains[at] = gain
    parts, out = np.fft.irfft(pitches * gains, size) * window, np.zeros(len(padded))
    for at in range(count):
        out[at * hop : at * hop + size] += parts[at]
    return (out / 1.5)[size : size + len(sound)].astype(np.float32)


def turned_up(sound: np.ndarray, dice: np.random.Generator) -> np.ndarray:
    """A phone turns a quiet microphone up by itself, and the room with it."""
    gain, loud, target, out = 1.0, 0.0, dice.uniform(0.05, 0.12), np.empty_like(sound)
    for at in range(0, len(sound), 160):
        part = sound[at : at + 160]
        loud += (np.sqrt((part**2).mean()) - loud) * 0.015
        wanted = min(dice.uniform(10, 30), target / max(0.0005, loud))
        gain += (wanted - gain) * (0.037 if wanted < gain else 0.0056)
        out[at : at + 160] = part * gain
    return out


def sung(sound: np.ndarray, dice: np.random.Generator) -> np.ndarray | None:
    """Speech, drawn out, with its pitch on the notes of a scale and some vibrato."""
    import pyworld

    pitch, time = pyworld.harvest(sound.astype(np.float64), RATE, frame_period=5.0)
    shape, breath = pyworld.cheaptrick(sound.astype(np.float64), pitch, time, RATE), pyworld.d4c(sound.astype(np.float64), pitch, time, RATE)
    size = int(len(pitch) * dice.uniform(1.5, 2.6))
    source = np.linspace(0, len(pitch) - 1.001, size).astype(int)
    voiced = pitch[source] > 0
    if voiced.sum() < 40:
        return None
    base = np.median(pitch[source][voiced]) * 2 ** (dice.uniform(-2, 7) / 12)
    scale, note, at, tune = [0, 2, 4, 5, 7, 9, 11, 12, 14, 16], int(dice.integers(0, 6)), 0, np.zeros(size)
    while at < size:
        lasts = int(dice.uniform(0.25, 0.8) / 0.005)
        note = int(np.clip(note + dice.integers(-2, 3), 0, 9))
        tune[at : at + lasts] = base * 2 ** (scale[note] / 12)
        at += lasts
    vibrato = 2 ** (np.sin(2 * np.pi * 5.5 * np.arange(size) * 0.005) * dice.uniform(0, 0.35) / 12)
    tune = np.convolve(tune, np.ones(9) / 9, "same") * vibrato
    return pyworld.synthesize(np.where(voiced, tune, 0.0), shape[source], breath[source], RATE, 5.0).astype(np.float32)


def learn(folder: Path, check: Path, target: Path, size: int, steps: int) -> None:
    import jax
    import jax.numpy as jnp
    import optax

    def counts(about: np.ndarray, speaks: np.ndarray) -> np.ndarray:
        """While the clerk speaks, the page has his loudness to go by as well. There a caller who isn't found is worse than a false alarm."""
        his = np.convolve(10 ** (about[:, -1] * 2) - 0.003 > 0.02, np.ones(11))[: len(about)] > 0  # Or did a moment ago.
        return np.where(speaks == LEFT_OUT, 0, np.where(speaks == CALLER, np.where(his, 3, 1.3), np.where(his, 0.35, 1))).astype(np.float16)

    def scenes(where: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        names = sorted(where.glob("*.about"))
        speaks = [np.fromfile(name.with_suffix(".speaks"), np.uint8) for name in names]
        about = [np.fromfile(name, np.float32).reshape(len(said), -1) for name, said in zip(names, speaks)]
        weights = [counts(one, said) for one, said in zip(about, speaks)]
        return np.stack([one.astype(np.float16) for one in about]), np.stack(speaks), np.stack(weights)

    (about, speaks, weights), (other, others, _) = scenes(folder), scenes(check)
    inputs = about.shape[2]
    some = about[::3].reshape(-1, inputs).astype(np.float32)
    mean, std = some.mean(axis=0), some.std(axis=0) + 1e-3
    keys = jax.random.split(jax.random.PRNGKey(0), 4)
    draw = lambda key, rows, columns: jax.random.normal(key, (rows, columns)) / np.sqrt(columns)  # noqa: E731
    net = {
        "inw": draw(keys[0], size, inputs), "inb": jnp.zeros(size), "wx": draw(keys[1], 3 * size, size), "wh": draw(keys[2], 3 * size, size),
        "b": jnp.zeros(3 * size).at[:size].set(-1.0), "ow": draw(keys[3], 1, size), "ob": jnp.zeros(1),
    }

    def answers(net, given):  # The same sums as closest.ts.
        now = jnp.tanh(given @ net["inw"].T + net["inb"])

        def step(state, part):
            gates, before = part @ net["wx"].T + net["b"], state @ net["wh"].T
            update, reset = jnp.split(jax.nn.sigmoid(gates[:, : 2 * size] + before[:, : 2 * size]), 2, axis=1)
            state = (1 - update) * state + update * jnp.tanh(gates[:, 2 * size :] + reset * before[:, 2 * size :])
            return state, state

        _, states = jax.lax.scan(step, jnp.zeros((given.shape[0], size)), now.swapaxes(0, 1))
        return (states @ net["ow"].T + net["ob"])[:, :, 0].swapaxes(0, 1)

    def wrong(net, given, wanted, counted):
        apart = optax.sigmoid_binary_cross_entropy(answers(net, given), (wanted == CALLER).astype(jnp.float32))
        return (apart * counted).sum() / counted.sum() + 1e-5 * sum((net[name] ** 2).sum() for name in ("inw", "wx", "wh", "ow"))

    pace = optax.warmup_cosine_decay_schedule(3e-4, 4e-3, 100, steps, 1e-4)
    teacher = optax.chain(optax.clip_by_global_norm(1.0), optax.adamw(pace, weight_decay=1e-4))
    state = teacher.init(net)

    @jax.jit
    def lesson(net, state, given, wanted, counted):
        change, state = teacher.update(jax.grad(wrong)(net, given, wanted, counted), state, net)
        return optax.apply_updates(net, change), state

    fit = lambda given: (given.astype(np.float32) - mean) / std  # noqa: E731
    dice = np.random.default_rng(1)
    for number in range(steps):
        chosen = dice.integers(len(about), size=16)
        net, state = lesson(net, state, fit(about[chosen]), speaks[chosen], weights[chosen].astype(np.float32))
        if number % 500 == 499 or number == steps - 1:
            sure = np.concatenate([np.asarray(jax.jit(answers)(net, fit(other[at : at + 32]))) for at in range(0, len(other), 32)])
            nobody = np.sort(sure[others == NOBODY])
            found = [100 * (sure[others == CALLER] > nobody[int(share * len(nobody))]).mean() for share in (0.95, 0.99)]
            print(f"{number + 1}: finds {found[0]:.1f} % of the caller at 5 % false alarms, {found[1]:.1f} % at 1 %", flush=True)
    np.savez(target, mean=mean, std=std, **{name: np.asarray(value) for name, value in net.items()})


def main() -> None:
    ask = argparse.ArgumentParser()
    tasks = ask.add_subparsers(dest="task", required=True)
    sing = tasks.add_parser("sing")
    sing.add_argument("folder", type=Path)
    sing.add_argument("speech", nargs="+")
    make = tasks.add_parser("scenes")
    make.add_argument("sounds", type=Path)
    make.add_argument("folder", type=Path)
    make.add_argument("--count", type=int, default=1872)
    make.add_argument("--check", action="store_true", help="with the voices that are kept for checking")
    make.add_argument("--part", default="1/1")
    teach = tasks.add_parser("learn")
    for name in ("folder", "check", "target"):
        teach.add_argument(name, type=Path)
    teach.add_argument("--size", type=int, default=32)
    teach.add_argument("--steps", type=int, default=3000)
    given = ask.parse_args()
    if given.task == "learn":
        learn(given.folder, given.check, given.target, given.size, given.steps)
        return
    given.folder.mkdir(parents=True, exist_ok=True)
    if given.task == "sing":
        for number, path in enumerate(given.speech):
            if (made := sung(read(path, most_seconds=7), np.random.default_rng(number))) is not None:
                soundfile.write(given.folder / f"{number}.wav", made / np.abs(made).max() * 0.9, RATE)
        return
    sounds = Sounds(json.loads(given.sounds.read_text(encoding="utf-8")), given.check)
    part, of = (int(one) for one in given.part.split("/"))
    for number in range(part - 1, given.count, of):
        for kind, made in zip(("pcm", "speaks", "clerk"), Scene(sounds, (9_000_000 if given.check else 0) + number).make()):
            made.tofile(given.folder / f"{number}.{kind}")


if __name__ == "__main__":
    main()

"""Teaches the page's second network which of the voices is the one close to the microphone.

    python evals/loud-room/teach.py scenes <teach.json> scenes --count 2000        # Then "--check scenes-check --count 360": other voices.
    for part in 1 2 3 4; do PART=$part/4 node evals/loud-room/about.ts scenes & done; wait
    python evals/loud-room/teach.py learn scenes scenes-check closest.npz          # Needs jax and optax.
    python evals/loud-room/pack.py closest closest.npz frontend/src/listen/closest.bin

A scene is 40 seconds of a call: a caller close to the microphone, a clerk who talks and is talked over, and around them a song, a band,
a crowd, traffic or other talkers, now and then none. `teach.json` lists the recordings, as {"say": {"<speaker>": [files]}, "word": [files],
"sing": [files], "music": [files], "song": [files], "crowd": [files], "noise": [files]}. README.md says which ones we took. None of those
that calls.ts is measured with was among them: other voices, other songs.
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
NOBODY, CALLER, LEFT_OUT = 0, 1, 2


def by(decibels: float) -> float:
    return 10 ** (decibels / 20)


def levels(sound: np.ndarray, size: int = 320) -> np.ndarray:
    return np.sqrt((sound[: len(sound) // size * size].reshape(-1, size) ** 2).mean(axis=1) + 1e-12)


def loudness(sound: np.ndarray, spoken: bool) -> float:
    found = levels(sosfilt(VOICE, sound))
    if spoken:
        found = found[found > found.max() * 0.03]
    return float(np.sqrt((found**2).mean())) + 1e-7


class Sounds:
    def __init__(self, listed: dict, check: bool) -> None:
        speakers = sorted(listed["say"])
        self.say = {who: listed["say"][who] for at, who in enumerate(speakers) if (at % CHECKED == 0) is check}
        self.files = {kind: files for kind, files in listed.items() if kind != "say"}
        self.read: dict[str, np.ndarray] = {}

    def get(self, path: str) -> np.ndarray:
        if path not in self.read:
            sound, rate = soundfile.read(path, dtype="float32", always_2d=True)
            shared = np.gcd(rate, RATE)
            self.read[path] = resample_poly(sound.mean(axis=1), RATE // shared, rate // shared).astype(np.float32)
        return self.read[path]


class Scene:
    def __init__(self, sounds: Sounds, seed: int) -> None:
        self.sounds, self.dice = sounds, np.random.default_rng(seed)
        self.size = SECONDS * RATE

    def one_of(self, some: list):
        return some[self.dice.integers(len(some))]

    def room(self, sound: np.ndarray, far: bool) -> np.ndarray:
        """Close to the microphone it is dry. From across a room, or out of a loudspeaker, it echoes."""
        dice = self.dice
        lasts, direct = (dice.uniform(0.25, 1.1), dice.uniform(-8, 4)) if far else (dice.uniform(0.12, 0.45), dice.uniform(8, 28))
        time = np.arange(max(200, int(lasts * RATE))) / RATE
        echo = dice.standard_normal(len(time)) * 10 ** (-3 * time / lasts)
        echo[: int(dice.uniform(0.002, 0.012) * RATE)] = 0
        first = np.zeros(len(time))
        first[0] = 1
        for _ in range(4):
            first[int(dice.uniform(0.002, 0.03) * RATE)] += dice.uniform(-0.4, 0.4)
        way = first / np.sqrt((first**2).sum()) * by(direct) + echo / np.sqrt((echo**2).sum())
        return oaconvolve(sound, way)[: len(sound)].astype(np.float32)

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
        sound = self.sounds.get(path)
        return np.resize(np.roll(sound, -int(self.dice.integers(len(sound)))), self.size).astype(np.float32)

    def around(self, caller: str) -> np.ndarray | None:
        dice, files = self.dice, self.sounds.files
        kind = dice.choice(list(AROUND), p=list(AROUND.values()))
        if kind == "none":
            return None
        if kind in ("music", "song"):
            sound = self.over_and_over(self.one_of(files[kind]))
            sound = self.tone(self.room(sound, far=True) if dice.random() < 0.75 else sound)
        elif kind == "sing":  # Speech whose pitch was put on the notes of a scale, over a band.
            sung, band = self.one_after_the_other(files["sing"]), self.over_and_over(self.one_of(files["music"]))
            band *= loudness(sung, True) / loudness(band, False) * by(dice.uniform(-14, 4))
            sound = self.tone(self.room(sung + band, far=dice.random() < 0.8))
        elif kind == "talker":
            sound = np.zeros(self.size, np.float32)
            others = [who for who in self.sounds.say if who != caller]
            for _ in range(dice.choice([1, 1, 1, 2, 3])):
                sound += self.room(self.one_after_the_other(self.sounds.say[self.one_of(others)]), far=True) * by(dice.uniform(-6, 0))
        else:
            sound = self.over_and_over(self.one_of(files[kind]))
        return sound / loudness(sound, spoken=kind == "talker") * 0.05

    def make(self) -> tuple[np.ndarray, np.ndarray]:
        """What the microphone takes, and for each 32 ms of it whether the caller speaks."""
        dice, say = self.dice, self.sounds.say
        me, him = dice.choice(sorted(say), 2, replace=False)
        loud = by(dice.uniform(-14, 6)) if dice.random() < 0.75 else by(dice.uniform(-32, -12))
        silent = dice.random() < 0.08
        near, clerk = np.zeros(self.size, np.float32), np.zeros(self.size + 20 * RATE, np.float32)
        speaks = np.zeros(self.size // CHUNK, np.uint8)
        at = int(dice.uniform(0.5, 3) * RATE)
        while at < self.size - 2 * RATE:
            if dice.random() < 0.7:  # He says something first, and one time in three the caller talks over him.
                line = np.concatenate([self.sounds.get(self.one_of(say[him])) for _ in range(dice.choice([1, 1, 2, 3]))])
                clerk[at : at + len(line)] += (line / loudness(line, True) * 0.09)[: len(clerk) - at]
                over = dice.random() < 0.33
                began, at = at, at + int(dice.uniform(0.25, 0.9) * len(line)) if over else at + len(line) + int((0.1 + dice.exponential(0.7)) * RATE)
                if over and dice.random() < 0.6:
                    clerk[at + int(dice.uniform(0.15, 0.6) * RATE) : began + len(line)] = 0  # He stops.
            if at >= self.size - 2 * RATE:
                break
            if silent or dice.random() < 0.1:
                at += int(dice.uniform(1, 4) * RATE)
                continue
            line = self.sounds.get(self.one_of(self.sounds.files["word"]) if dice.random() < 0.35 else self.one_of(say[me])) * by(dice.uniform(-3, 3))
            line = line[: self.size - 2 * RATE - at]
            near[at : at + len(line)] += line
            parts = levels(line, 160)
            for part in np.flatnonzero(parts > parts.max() * 0.035):
                speaks[min(len(speaks) - 1, (at + part * 160 + 80) // CHUNK)] = CALLER
            at += len(line) + int(dice.uniform(0.9, 4) * RATE)
        near = self.tone(self.room(near, far=False))
        near *= 0.05 * loud / (loudness(near, True) if speaks.any() else 1)
        sound = near + dice.standard_normal(self.size).astype(np.float32) * by(dice.uniform(-82, -60))
        if (around := self.around(me)) is not None:
            strength = np.full(self.size, by(-dice.uniform(-3, 15)) * loud, np.float32)
            change = int(dice.uniform(4, 28) * RATE)
            strength[:change] *= dice.choice([1, 1, 1, 1, 0.02, 0.4])  # The song before it was quieter, or there was none.
            sound += around * strength
        # He comes back out of a phone's loudspeaker, a little or a lot.
        back = by(dice.uniform(-60, -34)) if dice.random() < 0.45 else by(dice.uniform(-34, -3))
        late = int(dice.uniform(0.01, 0.2) * RATE)
        echo = np.concatenate([np.zeros(late, np.float32), self.room(clerk[: self.size], far=False) * back])[: self.size]
        # Where only he is heard, nothing is taught: how loud he is decides there (over-him.ts), and not this network.
        power = lambda some: (sosfilt(VOICE, some)[: len(speaks) * CHUNK].reshape(-1, CHUNK) ** 2).mean(axis=1)  # noqa: E731
        speaks[(speaks == NOBODY) & (power(echo) > 0.1 * power(sound - near)) & (power(echo) > 1e-9)] = LEFT_OUT
        for edge in np.flatnonzero(np.diff((speaks == CALLER).astype(int), prepend=0)):
            speaks[max(0, edge - 1) : edge + 1] = LEFT_OUT
        sound += echo
        if dice.random() < 0.45:
            sound = turned_up(sound, dice)
        return (np.clip(sound, -1, 1) * 32767).astype(np.int16), speaks


def turned_up(sound: np.ndarray, dice: np.random.Generator) -> np.ndarray:
    """A phone turns a quiet microphone up by itself, and the room with it."""
    gain, loud, target, out = 1.0, 0.0, dice.uniform(0.05, 0.12), np.empty_like(sound)
    for at in range(0, len(sound), 160):
        part = sound[at : at + 160]
        loud += (np.sqrt((part**2).mean()) - loud) * 0.015
        wanted = min(20, target / max(0.0005, loud))
        gain += (wanted - gain) * (0.037 if wanted < gain else 0.0056)
        out[at : at + 160] = part * gain
    return out


def learn(folder: Path, check: Path, target: Path, size: int, steps: int) -> None:
    import jax
    import jax.numpy as jnp
    import optax

    def read(where: Path) -> tuple[np.ndarray, np.ndarray]:
        names = sorted(where.glob("*.about"))
        speaks = [np.fromfile(name.with_suffix(".speaks"), np.uint8) for name in names]
        about = [np.fromfile(name, np.float32).reshape(len(said), -1).astype(np.float16) for name, said in zip(names, speaks)]
        return np.stack(about), np.stack(speaks)

    (about, speaks), (other, others) = read(folder), read(check)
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

    def wrong(net, given, wanted):
        counts = jnp.where(wanted == LEFT_OUT, 0.0, jnp.where(wanted == CALLER, 1.3, 1.0))
        apart = optax.sigmoid_binary_cross_entropy(answers(net, given), (wanted == CALLER).astype(jnp.float32))
        return (apart * counts).sum() / counts.sum() + 1e-5 * sum((net[name] ** 2).sum() for name in ("inw", "wx", "wh", "ow"))

    pace = optax.warmup_cosine_decay_schedule(3e-4, 4e-3, 100, steps, 1e-4)
    teacher = optax.chain(optax.clip_by_global_norm(1.0), optax.adamw(pace, weight_decay=1e-4))
    state = teacher.init(net)

    @jax.jit
    def lesson(net, state, given, wanted):
        change, state = teacher.update(jax.grad(wrong)(net, given, wanted), state, net)
        return optax.apply_updates(net, change), state

    fit = lambda given: (given.astype(np.float32) - mean) / std  # noqa: E731
    dice = np.random.default_rng(1)
    for number in range(steps):
        chosen = dice.integers(len(about), size=16)
        net, state = lesson(net, state, fit(about[chosen]), speaks[chosen])
        if number % 500 == 499 or number == steps - 1:
            sure = np.concatenate([np.asarray(jax.jit(answers)(net, fit(other[at : at + 32]))) for at in range(0, len(other), 32)])
            nobody = np.sort(sure[others == NOBODY])
            found = [100 * (sure[others == CALLER] > nobody[int(share * len(nobody))]).mean() for share in (0.95, 0.99)]
            print(f"{number + 1}: finds {found[0]:.1f} % of the caller at 5 % false alarms, {found[1]:.1f} % at 1 %", flush=True)
    np.savez(target, mean=mean, std=std, **{name: np.asarray(value) for name, value in net.items()})


def main() -> None:
    ask = argparse.ArgumentParser()
    tasks = ask.add_subparsers(dest="task", required=True)
    make = tasks.add_parser("scenes")
    make.add_argument("sounds", type=Path)
    make.add_argument("folder", type=Path)
    make.add_argument("--count", type=int, default=2000)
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
    sounds = Sounds(json.loads(given.sounds.read_text(encoding="utf-8")), given.check)
    part, of = (int(one) for one in given.part.split("/"))
    for number in range(part - 1, given.count, of):
        sound, speaks = Scene(sounds, (9_000_000 if given.check else 0) + number).make()
        sound.tofile(given.folder / f"{number}.pcm")
        speaks.tofile(given.folder / f"{number}.speaks")


if __name__ == "__main__":
    main()

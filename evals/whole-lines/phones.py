"""What a phone's own echo canceller leaves of his voice in the microphone, sample for sample with each line.

    python evals/whole-lines/phones.py <folder of sounds>        # Needs numpy, scipy and aec-audio-processing.

The loudspeaker, the way to the microphone and the hand that holds the phone are made up. The canceller is a real one: WebRTC's, which
browsers other than an iPhone's use. Mostly it leaves nothing at all, and now and then a scrap of him that is as loud as a caller.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from aec_audio_processing import AudioProcessor
from scipy.signal import butter, oaconvolve, sosfilt

RATE = 48_000
FRAME = RATE // 100
CALLER = 10 ** (-26 / 20)  # As in make_calls.py.
PHONES = {
    # Louder than a caller in dB, echoes in the room, delay (seconds each), how hard the loudspeaker is driven, and what the phone does about it.
    "phone-canceller-works": (6, 0.12, 0.045, 1.0, {"enable_aec": True, "enable_ns": True}),
    "phone-driven-hard": (12, 0.15, 0.06, 9.0, {"enable_aec": True, "enable_ns": True}),
    "phone-driven-hard-volume-control": (12, 0.15, 0.06, 9.0, {"enable_aec": True, "enable_ns": True, "enable_agc": True}),
    "phone-moved-about": (8, 0.2, 0.05, 4.0, {"enable_aec": True, "enable_ns": True, "enable_agc": True}),
    "no-canceller": (0, 0.12, 0.045, 2.0, None),
}


def loudness(sound: np.ndarray) -> float:
    levels = np.sqrt((sound[: len(sound) // 960 * 960].reshape(-1, 960) ** 2).mean(axis=1) + 1e-12)
    return float(np.sqrt((levels[levels > levels.max() * 0.03] ** 2).mean()))


def way_back(sound: np.ndarray, dice: np.random.Generator, room: float, late: float, drive: float) -> np.ndarray:
    """Out of the loudspeaker, through the air, and into the microphone."""
    time = np.arange(int(room * RATE)) / RATE
    echo = dice.standard_normal(len(time)) * 10 ** (-3 * time / room) * 0.03
    echo[0], echo[int(0.0012 * RATE)], echo[int(0.004 * RATE)] = 1, 0.5, -0.3
    small = sosfilt(butter(2, [350, 7000], "bandpass", fs=RATE, output="sos"), np.tanh(drive * sound) / drive)
    return np.concatenate([np.zeros(int(late * RATE)), oaconvolve(small, echo / np.sqrt((echo**2).sum()))])[: len(sound)]


def main() -> None:
    folder = Path(sys.argv[1])
    dice = np.random.default_rng(5)
    for name, (louder, room, late, drive, phone) in PHONES.items():
        (folder / "left" / name).mkdir(parents=True, exist_ok=True)
        canceller = None
        if phone:
            canceller = AudioProcessor(**{"enable_aec": False, "enable_ns": False, "enable_agc": False, "enable_vad": False, **phone})
            canceller.set_stream_format(RATE, 1, RATE, 1)
            canceller.set_reverse_stream_format(RATE, 1)
            canceller.set_stream_delay(round((late + 0.02) * 1000))
        for path in sorted((folder / "clerk").glob("*.f32")):  # One line after the other, as on a call: the canceller learns.
            said = np.concatenate([np.fromfile(path, np.float32), np.zeros(int(0.6 * RATE), np.float32)])
            said = said[: len(said) // FRAME * FRAME]
            back = way_back(said, dice, room, late, drive)
            back *= CALLER * 10 ** (louder / 20) / loudness(back)
            if "moved" in name:  # In the middle of the line the hand moves.
                other = way_back(said, dice, room, late + 0.002, drive)
                turn = np.clip((np.arange(len(said)) - len(said) // 2) / (0.2 * RATE), 0, 1)
                back = back * (1 - turn) + other * (loudness(back) * 10 ** (4 / 20) / loudness(other)) * turn
            heard = np.clip(back + dice.standard_normal(len(said)) * 10 ** (-68 / 20), -1, 1)
            if canceller:
                as_bytes = lambda some: (np.clip(some, -1, 1) * 32767).astype(np.int16).tobytes()  # noqa: E731
                for at in range(0, len(said), FRAME):
                    canceller.process_reverse_stream(as_bytes(said[at : at + FRAME]))
                    heard[at : at + FRAME] = np.frombuffer(canceller.process_stream(as_bytes(heard[at : at + FRAME])), np.int16) / 32768
            heard.astype(np.float32).tofile(folder / "left" / name / path.name)
        print(name)


if __name__ == "__main__":
    main()

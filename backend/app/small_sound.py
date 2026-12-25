"""Speech at a quarter of its size, for a weak line: 4 bits for each sample instead of 16 (IMA ADPCM).

Each piece stands by itself. It begins with four bytes, its first sample and how wide the steps are, so nothing goes wrong with
the next one when a piece is dropped. The page does the same in frontend/src/small-sound.ts.
"""

from __future__ import annotations

import struct
from array import array

_STEPS = (
    7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143,
    157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552,
    1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487,
    12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767,
)  # fmt: skip
LONGEST = 4 + 8000  # Bytes: a second from the microphone. The page sends less.
_WIDER = (-1, -1, -1, -1, 2, 4, 6, 8)
# By step: what each of the 16 codes adds, and the step after it.
_ADDS = [[(1 - 2 * (code >> 3)) * ((2 * (code & 7) + 1) * step >> 3) for code in range(16)] for step in _STEPS]
_NEXT = [[min(88, max(0, at + _WIDER[code & 7])) for code in range(16)] for at in range(89)]


def squeeze(pcm: bytes, at: int = 0) -> tuple[bytes, int]:
    """16-bit sound made small, and the step to begin the next piece with, so that it starts as fine as this one ended."""
    samples = array("h", pcm[: len(pcm) // 2 * 2])
    if not samples:
        return b"", at
    if len(samples) % 2:
        samples.append(samples[-1])
    now = samples[0]
    out = bytearray(struct.pack("<hBx", now, at))
    codes = bytearray()
    for sample in samples:
        off = sample - now
        step = _STEPS[at]
        if off < 0:
            code = min(7, -4 * off // step) | 8
        else:
            code = min(7, 4 * off // step)
        now += _ADDS[at][code]
        now = 32767 if now > 32767 else -32768 if now < -32768 else now
        at = _NEXT[at][code]
        codes.append(code)
    out += bytes(low | high << 4 for low, high in zip(codes[::2], codes[1::2]))
    return bytes(out), at


def unfold(small: bytes) -> bytes:
    """The sound again. A piece that is broken, or longer than a page sends, is no sound."""
    if not 4 < len(small) <= LONGEST or small[2] > 88:
        return b""
    now, at = struct.unpack_from("<hB", small)
    samples = array("h")
    for both in small[4:]:
        for code in (both & 15, both >> 4):
            now += _ADDS[at][code]
            now = 32767 if now > 32767 else -32768 if now < -32768 else now
            at = _NEXT[at][code]
            samples.append(now)
    return samples.tobytes()

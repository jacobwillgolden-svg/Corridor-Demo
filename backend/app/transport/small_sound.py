"""His voice in four bits a sample instead of sixteen (IMA ADPCM): 96 kilobits a second, where a weak phone line carries 300 and the
plain sound needs 384. frontend/src/small-sound.ts reads it."""

from __future__ import annotations

from array import array

_STEPS = (
    7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230,
    253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327,
    3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767,
)
_NEXT = (-1, -1, -1, -1, 2, 4, 6, 8)


class SmallSound:
    """One call's packer. Each piece begins with the sample before it and the size of the first step, so it can be read alone."""

    def __init__(self) -> None:
        self._at = 0
        self._index = 0
        self._odd = b""

    def pack(self, pcm: bytes) -> bytes:
        """16 bits a sample. An odd one waits for the next piece. It takes a hundredth of the time the sound lasts."""
        pcm = self._odd + pcm
        even = len(pcm) // 4 * 4
        pcm, self._odd = pcm[:even], pcm[even:]
        at, index = self._at, self._index
        out = bytearray(at.to_bytes(2, "little", signed=True) + bytes((index, 0)))
        low = None
        for sample in array("h", pcm):
            step = _STEPS[index]
            off = sample - at
            code = 0
            if off < 0:
                code, off = 8, -off
            by = step >> 3
            if off >= step:
                code |= 4
                off -= step
                by += step
            step >>= 1
            if off >= step:
                code |= 2
                off -= step
                by += step
            step >>= 1
            if off >= step:
                code |= 1
                by += step
            at = max(-32768, at - by) if code & 8 else min(32767, at + by)
            index = min(88, max(0, index + _NEXT[code & 7]))
            if low is None:
                low = code
            else:
                out.append(low | code << 4)
                low = None
        self._at, self._index = at, index
        return bytes(out)

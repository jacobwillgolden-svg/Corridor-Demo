"""Packs the weights of the two networks for the page, one byte a number.

    python evals/loud-room/pack.py speech <its 16 kHz .onnx file> frontend/src/listen/speech.bin
    python evals/loud-room/pack.py closest closest.npz frontend/src/listen/closest.bin

The first file is published by its makers, see frontend/public/listen/speech-LICENSE.txt. Its first layer is a plain Fourier transform, which
speech.ts works out by itself. The second comes from teach.py.
"""

import sys

import numpy as np


def packed(weights: np.ndarray, bias: np.ndarray) -> bytes:
    """A scale and a bias for each output, then its weights."""
    rows = weights.reshape(weights.shape[0], -1)
    scale = np.maximum(np.abs(rows).max(axis=1), 1e-9) / 127
    return np.stack([scale, bias], axis=1).astype("<f4").tobytes() + np.round(rows / scale[:, None]).astype(np.int8).tobytes()


def speech(path: str) -> bytes:
    import onnx
    from onnx import numpy_helper

    found = {one.name.removeprefix("model."): numpy_helper.to_array(one) for one in onnx.load(path).graph.initializer}
    names = [(f"encoder.{at}.reparam_conv.weight", f"encoder.{at}.reparam_conv.bias") for at in range(4)]
    names += [("decoder.rnn.weight_ih", "decoder.rnn.bias_ih"), ("decoder.rnn.weight_hh", "decoder.rnn.bias_hh"), ("decoder.decoder.2.weight", "decoder.decoder.2.bias")]
    return b"".join(packed(found[weight], found[bias]) for weight, bias in names)


def closest(path: str) -> bytes:
    found = np.load(path)
    usual = np.concatenate([found["mean"], found["std"]]).astype("<f4").tobytes()
    zeros = np.zeros(len(found["wh"]))
    return usual + packed(found["inw"], found["inb"]) + packed(found["wx"], found["b"]) + packed(found["wh"], zeros) + packed(found["ow"], found["ob"])


if __name__ == "__main__":
    kind, source, target = sys.argv[1:]
    out = {"speech": speech, "closest": closest}[kind](source)
    with open(target, "wb") as file:
        file.write(out)
    print(len(out), "bytes")

"""A phone's connection on this machine: two network rooms, and a line between them that is late and loses packets.

    sudo python evals/whole-lines/phone_line.py --late 150 --loss 0.02 --kbits 4000 --gaps 8,0.5,2.5 [--seconds 600]

Linux only. `ip netns exec desk ...` runs a server, on 10.77.0.1, and `ip netns exec phone ...` a client. Both have the kernel's own TCP.
`--gaps`: about every 8 seconds nothing gets through for 0.5 to 2.5 seconds. What waits is kept, up to a second and a half of it.
"""

from __future__ import annotations

import argparse
import fcntl
import heapq
import os
import random
import select
import struct
import subprocess
import time

ENDS = {"desk": ("10.77.0.1", "10.77.0.2"), "phone": ("10.77.0.2", "10.77.0.1")}


def ip(*words: str) -> None:
    subprocess.run(["ip", *words], check=True)


def cable(end: str, line: str) -> int:
    """The end of the line in one room. What the kernel sends there is read here."""
    file = os.open("/dev/net/tun", os.O_RDWR | os.O_NONBLOCK)
    room = end + line
    name = f"line-{room}"
    fcntl.ioctl(file, 0x400454CA, struct.pack("16sH", name.encode(), 0x0001 | 0x1000))  # TUNSETIFF, a plain IP tunnel.
    here, there = ENDS[end]
    ip("netns", "add", room)
    ip("link", "set", name, "netns", room)
    for words in (["addr", "add", here, "peer", there, "dev", name], ["link", "set", name, "mtu", "1400", "up"], ["link", "set", "lo", "up"]):
        subprocess.run(["ip", "-n", room, *words], check=True)
    return file


def main() -> None:
    ask = argparse.ArgumentParser()
    ask.add_argument("--late", type=float, default=150, help="milliseconds, one way")
    ask.add_argument("--loss", type=float, default=0.02)
    ask.add_argument("--kbits", type=float, default=4000)
    ask.add_argument("--gaps", default="", help="every, least, most: seconds")
    ask.add_argument("--seconds", type=float, default=600)
    ask.add_argument("--seed", type=int, default=1)
    ask.add_argument("--name", default="", help="for a second line beside the first: its rooms are desk<name> and phone<name>")
    given = ask.parse_args()
    dice = random.Random(given.seed)
    every, least, most = (float(one) for one in given.gaps.split(",")) if given.gaps else (0, 0, 0)
    for end in ENDS:
        subprocess.run(["ip", "netns", "del", end + given.name], capture_output=True, check=False)
    files = [cable(end, given.name) for end in ENDS]
    print("ready", flush=True)
    a_second = given.kbits * 1000 / 8
    free = dict.fromkeys(files, 0.0)  # When the line has sent all that waits, each way.
    under_way: list[tuple[float, int, int, bytes]] = []
    began = time.monotonic()
    gap_from = began + every * (0.5 + dice.random()) if every else float("inf")
    gap_to = gap_from + dice.uniform(least, most) if every else float("inf")
    count = 0
    while (now := time.monotonic()) < began + given.seconds:
        if now > gap_to:
            gap_from = now + every * (0.5 + dice.random())
            gap_to = gap_from + dice.uniform(least, most)
        while under_way and under_way[0][0] <= now:
            os.write(under_way[0][2], heapq.heappop(under_way)[3])
        wait = min(0.2, max(0.0, under_way[0][0] - now)) if under_way else 0.2
        for file in select.select(files, [], [], wait)[0]:
            while True:
                try:
                    packet = os.read(file, 2048)
                except BlockingIOError:
                    break
                now = time.monotonic()
                starts = max(now, free[file])
                if gap_from <= starts < gap_to:
                    starts = gap_to
                if starts - now > 1.5 + (gap_to - now if gap_from <= now < gap_to else 0) or dice.random() < given.loss:
                    continue
                free[file] = starts + len(packet) / a_second
                count += 1
                heapq.heappush(under_way, (free[file] + given.late / 1000, count, files[1 - files.index(file)], packet))


if __name__ == "__main__":
    main()

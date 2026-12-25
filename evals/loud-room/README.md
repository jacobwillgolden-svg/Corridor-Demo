# Somebody calls from a loud room

A test bench of made-up calls. Somebody says the lines of a real transfer into a headset or a phone, with a song, a crowd,
traffic or another talker around them, up to as loud as they are. The page's own code listens, and the bench writes down
whether it heard the whole line, how soon it knew that the line was over, and how much of the noise it sent along.

`browser.ts` is a made-up browser on made-up time, so an hour of calls takes about a minute, and `src/live.ts` and
`public/live-mic.js` run in it as they are. `calls.ts` is the caller, the room and a desk that answers as our server does. The
clerk's voice comes back into the microphone, so talking over him is real too.

## Before and after, on 25 December 2026

170 calls with 907 lines, in ten voices. Before is the page that went by loudness, after is the one with the two networks. "Noise sent" is
what goes along as speech without being any. "He is held up": the clerk stops in the middle of his question although nobody has said a word.
21 s is a line that never ended.

| Around the caller | Caller above it | Lines | Heard whole | Ended in time | Late, middle / worst tenth | Noise sent, s a line | He is held up | Right | Wrong | Ask again |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| quiet |  | 54 | 94 % → 100 % | 94 % → 100 % | 0.4 / 0.6 s → 0.6 / 0.6 s | 0.0 → 0.1 | 0 % | 87 % → 93 % | 2 % | 11 % → 6 % |
| low voice |  | 53 | 85 % → 96 % | 85 % → 96 % | 0.4 / 0.5 s → 0.6 / 0.6 s | 0.0 → 0.1 | 0 % | 89 % → 98 % | 0 % | 11 % → 2 % |
| traffic | 10 dB | 53 | 45 % → 96 % | 45 % → 96 % | 0.5 / 21.0 s → 0.6 / 0.7 s | 2.2 → 0.2 | 26 % → 2 % | 49 % → 98 % | 0 % | 51 % → 2 % |
| traffic | 5 dB | 54 | 11 % → 94 % | 11 % → 85 % | 21.0 / 21.0 s → 0.6 / 1.2 s | 3.0 → 0.2 | 28 % → 4 % | 9 % → 85 % | 0 % → 4 % | 91 % → 11 % |
| traffic | 0 dB | 53 | 2 % → 94 % | 2 % → 85 % | 21.0 / 21.0 s → 0.6 / 1.5 s | 3.7 → 0.7 | 29 % → 6 % | 2 % → 70 % | 0 % → 9 % | 98 % → 21 % |
| crowd | 10 dB | 53 | 64 % → 100 % | 62 % → 100 % | 0.4 / 21.0 s → 0.6 / 0.7 s | 1.1 → 0.4 | 20 % → 6 % | 70 % → 96 % | 4 % → 0 % | 26 % → 4 % |
| crowd | 5 dB | 54 | 26 % → 98 % | 26 % → 94 % | 21.0 / 21.0 s → 0.6 / 0.9 s | 1.1 → 0.5 | 20 % → 4 % | 30 % → 89 % | 0 % → 2 % | 70 % → 9 % |
| crowd | 0 dB | 53 | 4 % → 83 % | 2 % → 68 % | 21.0 / 21.0 s → 0.7 / 2.1 s | 1.4 → 0.7 | 20 % → 8 % | 2 % → 68 % | 0 % → 4 % | 98 % → 28 % |
| music | 10 dB | 53 | 17 % → 98 % | 15 % → 96 % | 21.0 / 21.0 s → 0.6 / 0.8 s | 3.6 → 0.0 | 28 % → 0 % | 19 % → 91 % | 0 % → 2 % | 81 % → 8 % |
| music | 5 dB | 54 | 11 % → 96 % | 7 % → 93 % | 21.0 / 21.0 s → 0.7 / 0.9 s | 4.8 → 0.1 | 30 % → 0 % | 17 % → 94 % | 0 % → 2 % | 83 % → 4 % |
| music | 0 dB | 53 | 15 % → 83 % | 8 % → 74 % | 21.0 / 21.0 s → 0.7 / 2.4 s | 4.1 → 0.7 | 33 % → 4 % | 17 % → 79 % | 0 % → 4 % | 83 % → 17 % |
| song | 10 dB | 53 | 62 % → 96 % | 62 % → 96 % | 0.3 / 21.0 s → 0.6 / 0.7 s | 1.0 → 0.2 | 20 % → 0 % | 62 % → 96 % | 2 % → 0 % | 36 % → 4 % |
| song | 5 dB | 54 | 20 % → 98 % | 20 % → 98 % | 21.0 / 21.0 s → 0.6 / 0.8 s | 1.3 → 0.1 | 20 % → 2 % | 22 % → 94 % | 0 % | 78 % → 6 % |
| song | 0 dB | 53 | 0 % → 91 % | 0 % → 91 % | 21.0 / 21.0 s → 0.6 / 0.9 s | 1.2 → 0.9 | 20 % → 4 % | 0 % → 79 % | 0 % → 6 % | 100 % → 15 % |
| talker | 10 dB | 53 | 68 % → 85 % | 64 % → 77 % | 0.4 / 21.0 s → 0.6 / 1.5 s | 3.9 → 0.9 | 34 % → 8 % | 68 % → 85 % | 0 % → 2 % | 32 % → 13 % |
| talker | 5 dB | 54 | 37 % → 85 % | 35 % → 69 % | 21.0 / 21.0 s → 0.8 / 2.6 s | 9.9 → 1.0 | 40 % → 8 % | 35 % → 72 % | 2 % → 4 % | 63 % → 24 % |
| talker | 0 dB | 53 | 15 % → 72 % | 11 % → 62 % | 21.0 / 21.0 s → 0.8 / 21.0 s | 11.7 → 1.9 | 43 % → 6 % | 13 % → 57 % | 0 % → 9 % | 87 % → 34 % |

**Before**, loudness alone decided, and that failed in both ways. Music that begins, or is there when the call does, was louder than the
little noise the page expected, so it opened a turn, and a steady beat kept that turn open until the 18 seconds were up: "Hearing you", while his
question stood there. Once the page had learned the music as noise, a caller had to be three times as loud, and wasn't heard at all.

**After**, what is weakest is another person close by who talks as loudly as the caller. Nothing but the distance tells the two apart, and
at 0 dB there's little left of it. In a quiet room the end of a line is noticed 0.2 s later than before.

**Right, wrong, ask again** is about the words. A free recogniser on our own machine wrote them down. It stands in for Google's, which wasn't
asked, so it says which of two versions is better, and not how often Google will be right. "Wrong" is another number than was said, or a yes for a
no, before the server has looked at it. Of 26 such lines, 25 were in noise, and the page said so for each of them. There the server takes no plain
"yes" for a read-back, and "yes, send it" and every number only if a second model hears the same (`backend/app/loud.py`). 7 of them had made
a yes of a "no" or a "wait": 6 a plain one, which counts for nothing there, and one "Yes, send it.", for which there's the second model.

An iPhone turns the microphone up and down by itself, and a page can't switch that off. The same calls with a volume control of that kind in
front of the page:

| Around the caller | Caller above it | Heard whole | Ended in time | He is held up |
| --- | --- | --- | --- | --- |
| quiet |  | 63 % → 100 % | 63 % → 100 % | 0 % |
| low voice |  | 92 % → 98 % | 92 % → 98 % | 0 % |
| traffic | 10 dB | 13 % → 100 % | 13 % → 100 % | 34 % → 0 % |
| traffic | 5 dB | 2 % → 96 % | 2 % → 87 % | 27 % → 8 % |
| traffic | 0 dB | 0 % → 85 % | 0 % → 81 % | 24 % → 10 % |
| crowd | 10 dB | 23 % → 100 % | 23 % → 100 % | 20 % → 8 % |
| crowd | 5 dB | 7 % → 87 % | 7 % → 85 % | 20 % → 12 % |
| crowd | 0 dB | 0 % → 74 % | 0 % → 68 % | 20 % → 19 % |
| music | 10 dB | 11 % → 94 % | 11 % → 94 % | 41 % → 0 % |
| music | 5 dB | 2 % → 96 % | 2 % → 94 % | 36 % → 0 % |
| music | 0 dB | 4 % → 64 % | 4 % → 55 % | 34 % → 8 % |
| song | 10 dB | 17 % → 98 % | 17 % → 98 % | 24 % → 2 % |
| song | 5 dB | 2 % → 94 % | 2 % → 94 % | 24 % → 10 % |
| song | 0 dB | 0 % → 87 % | 0 % → 87 % | 22 % → 4 % |
| talker | 10 dB | 26 % → 85 % | 26 % → 81 % | 72 % → 20 % |
| talker | 5 dB | 26 % → 78 % | 24 % → 63 % | 56 % → 20 % |
| talker | 0 dB | 2 % → 55 % | 2 % → 53 % | 44 % → 32 % |

What no bench can show: what a phone's own noise suppression makes of loud music before the page hears any of it.

## Run it

```sh
python evals/loud-room/make_calls.py sounds.json calls --set test                       # Needs numpy, scipy and soundfile.
for part in 1 2 3 4; do PART=$part/4 node evals/loud-room/calls.ts calls after & done; wait
python evals/loud-room/score.py calls after                                             # Or: ... calls before after, side by side.
```

A third argument of `calls.ts` is the `frontend` folder of another version, to compare with:
`git archive <commit> frontend/src frontend/public | tar x -C before`, then `... calls.ts calls out before/frontend`.

`sounds.json` lists the recordings: `lines` (kind, text, numbers and words that must be right), `clerk` (his lines), and for `tune`
and `test` the `voices` (each line's file) and `rooms` (each room's takes: file, start, seconds). What was set on `tune` is measured
on `test`, which has other voices and other songs.

`teach.py` taught the second network, on 1872 scenes of 40 seconds: its head says how. `about.ts` runs the first network over them, and `pack.py`
makes the files that the page loads.

## The sounds

None of them is in this repo. All are free to use:

- **The callers and the clerk**: free speech programs, 19 voices of both sexes with American, Canadian, Scottish, English and Indian
  accents, trained on CMU ARCTIC, LJ Speech, M-AILABS and other open recordings. To teach and tune, real people too: Speech Commands
  (CC BY 4.0) and the clean speech of MS-SNSD (CC BY 4.0, ODbL).
- **Songs**: "Swansong" by Josh Woodward (CC BY 3.0), "Slow Motion Dream" by Steven M Bryant (CC BY 3.0). For tuning, "Australia" and
  "I Don't Know" by Jenyfa Duncan (CC BY 4.0 and CC BY-SA 4.0).
- **Music without singing**: a dance track put together from the loops of Sonic Pi (CC0), "Vibe Ace" by Kevin MacLeod (CC BY 4.0), and
  the music of the free games Nexuiz, HyperRogue, Endgame: Singularity and Frets on Fire, as Ubuntu ships it.
- **Crowds, traffic, somebody at the next table**: the noise of MS-SNSD (CC0 and CC BY-SA 3.0), LibriSpeech (CC BY 4.0).

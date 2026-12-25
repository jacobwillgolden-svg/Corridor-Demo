# Somebody calls from a loud room

A test bench of made-up calls. Somebody says the lines of a real transfer into a headset or a phone, with a song, a crowd,
traffic or another talker around them, up to as loud as they are. The page's own code listens, and the bench writes down
whether it heard the whole line, how soon it knew that the line was over, and how much of the noise it sent along.

`browser.ts` is a made-up browser on made-up time, so an hour of calls takes about a minute, and `src/live.ts` and
`public/live-mic.js` run in it as they are. `calls.ts` is the caller, the room and a desk that answers as our server does. The
clerk's voice comes back into the microphone, so talking over him is real too.

## What it says of the page on 25 December 2026

170 calls with 907 lines, in ten voices. "Noise sent" is what goes along as speech without being any. "He is held up": the clerk
stops in the middle of his question although nobody has said a word.

| Around the caller | Caller above it | Lines | Heard whole | Ended in time | Late, middle / worst tenth | Noise sent, s a line | He is held up |
| --- | --- | --- | --- | --- | --- | --- | --- |
| quiet |  | 54 | 94 % | 94 % | 0.4 / 0.6 s | 0.0 | 0 % |
| low voice |  | 53 | 85 % | 85 % | 0.4 / 0.5 s | 0.0 | 0 % |
| traffic | 10 dB | 53 | 45 % | 45 % | 0.5 / 21.0 s | 2.2 | 26 % |
| traffic | 5 dB | 54 | 11 % | 11 % | 21.0 / 21.0 s | 3.0 | 28 % |
| traffic | 0 dB | 53 | 2 % | 2 % | 21.0 / 21.0 s | 3.7 | 29 % |
| crowd | 10 dB | 53 | 64 % | 62 % | 0.4 / 21.0 s | 1.1 | 20 % |
| crowd | 5 dB | 54 | 26 % | 26 % | 21.0 / 21.0 s | 1.1 | 20 % |
| crowd | 0 dB | 53 | 4 % | 2 % | 21.0 / 21.0 s | 1.4 | 20 % |
| music | 10 dB | 53 | 17 % | 15 % | 21.0 / 21.0 s | 3.6 | 28 % |
| music | 5 dB | 54 | 11 % | 7 % | 21.0 / 21.0 s | 4.8 | 30 % |
| music | 0 dB | 53 | 15 % | 8 % | 21.0 / 21.0 s | 4.1 | 33 % |
| song | 10 dB | 53 | 62 % | 62 % | 0.3 / 21.0 s | 1.0 | 20 % |
| song | 5 dB | 54 | 20 % | 20 % | 21.0 / 21.0 s | 1.3 | 20 % |
| song | 0 dB | 53 | 0 % | 0 % | 21.0 / 21.0 s | 1.2 | 20 % |
| talker | 10 dB | 53 | 68 % | 64 % | 0.4 / 21.0 s | 3.9 | 34 % |
| talker | 5 dB | 54 | 37 % | 35 % | 21.0 / 21.0 s | 9.9 | 40 % |
| talker | 0 dB | 53 | 15 % | 11 % | 21.0 / 21.0 s | 11.7 | 43 % |

The page goes by loudness alone, and that fails in both ways. Music that begins, or is there when the call does, is louder than the
little noise it expects, so it opens a turn, and a steady beat keeps that turn open until the 18 seconds are up: "Hearing you", while his
question stands there. Once it has learned the music as noise, a caller has to be three times as loud, and isn't heard at all.

What no bench can show: what a phone's own noise suppression makes of loud music before the page hears any of it. An iPhone
always turns the microphone up and down by itself, and a page can't switch that off.

## Run it

```sh
python evals/loud-room/make_calls.py sounds.json calls --set test                       # Needs numpy, scipy and soundfile.
for part in 1 2 3 4; do PART=$part/4 node evals/loud-room/calls.ts calls after & done; wait
python evals/loud-room/score.py calls after
```

A third argument of `calls.ts` is the `frontend` folder of another version, to compare with:
`git archive <commit> frontend/src frontend/public | tar x -C before`, then `... calls.ts calls out before/frontend`.

`sounds.json` lists the recordings: `lines` (kind, text, numbers and words that must be right), `clerk` (his lines), and for `tune`
and `test` the `voices` (each line's file) and `rooms` (each room's takes: file, start, seconds). What was set on `tune` is measured
on `test`, which has other voices and other songs.

## The sounds

None of them is in this repo. All are free to use:

- **The callers and the clerk**: free speech programs, 19 voices of both sexes with American, Canadian, Scottish, English and Indian
  accents, trained on CMU ARCTIC, LJ Speech, M-AILABS and other open recordings. To teach and tune, real people too: Speech Commands
  (CC BY 4.0) and the clean speech of MS-SNSD (CC BY 4.0, ODbL).
- **Songs**: "Swansong" by Josh Woodward (CC BY 3.0), "Slow Motion Dream" by Steven M Bryant (CC BY 3.0). For tuning, "Australia" and
  "I Don't Know" by Jenyfa Duncan (CC BY 4.0 and CC BY-SA 4.0).
- **Music without singing**: a club track put together from the loops of Sonic Pi (CC0), "Vibe Ace" by Kevin MacLeod (CC BY 4.0), and
  the music of the free games Nexuiz, HyperRogue, Endgame: Singularity and Frets on Fire, as Ubuntu ships it.
- **Crowds, traffic, somebody at the next table**: the noise of MS-SNSD (CC0 and CC BY-SA 3.0), LibriSpeech (CC BY 4.0).

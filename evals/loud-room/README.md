# Somebody calls from a loud room

A test bench of made-up calls. Somebody says the lines of a real transfer into a headset or a phone, with a song, a crowd,
traffic or another talker around them, up to as loud as they are. The page's own code listens, and the bench writes down
whether it heard the whole line, how soon it knew that the line was over, and how much of the noise it sent along.

`browser.ts` is a made-up browser on made-up time, so an hour of calls takes a few minutes, and `src/live.ts` and
`public/live-mic.js` run in it as they are. `calls.ts` is the caller, the room and a desk that answers as our server does. The
clerk's voice comes back into the microphone, so talking over him is real too.

## Before and after, on 25 December 2026

170 calls with 907 lines, in ten voices. Before is the page that went by loudness, after is the one with the two networks. "Noise sent" is
what goes along as speech without being any. "He is held up": the clerk stops in the middle of his question although nobody has said a word.
21 s is a line that never ended.

| Around the caller | Caller above it | Lines | Heard whole | Ended in time | Late, middle / worst tenth | Noise sent, s a line | He is held up | Right | Wrong | Ask again |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| quiet |  | 54 | 94 % → 100 % | 94 % → 100 % | 0.4 / 0.6 s → 0.6 / 0.6 s | 0.0 → 0.1 | 0 % | 87 % → 93 % | 2 % | 11 % → 6 % |
| low voice |  | 53 | 85 % → 98 % | 85 % → 98 % | 0.4 / 0.5 s → 0.6 / 0.6 s | 0.0 → 0.1 | 0 % | 89 % → 98 % | 0 % | 11 % → 2 % |
| traffic | 10 dB | 53 | 45 % → 100 % | 45 % → 100 % | 0.5 / 21.0 s → 0.6 / 0.7 s | 2.2 → 0.1 | 26 % → 2 % | 49 % → 100 % | 0 % | 51 % → 0 % |
| traffic | 5 dB | 54 | 11 % → 98 % | 11 % → 89 % | 21.0 / 21.0 s → 0.6 / 1.2 s | 3.0 → 0.3 | 28 % → 2 % | 9 % → 83 % | 0 % → 2 % | 91 % → 15 % |
| traffic | 0 dB | 53 | 2 % → 92 % | 2 % → 81 % | 21.0 / 21.0 s → 0.6 / 1.5 s | 3.7 → 0.8 | 29 % → 8 % | 2 % → 70 % | 0 % → 8 % | 98 % → 23 % |
| crowd | 10 dB | 53 | 64 % → 100 % | 62 % → 94 % | 0.4 / 21.0 s → 0.6 / 0.9 s | 1.1 → 0.5 | 20 % → 8 % | 70 % → 96 % | 4 % → 0 % | 26 % → 4 % |
| crowd | 5 dB | 54 | 26 % → 98 % | 26 % → 87 % | 21.0 / 21.0 s → 0.6 / 1.3 s | 1.1 → 0.7 | 20 % → 8 % | 30 % → 87 % | 0 % → 2 % | 70 % → 11 % |
| crowd | 0 dB | 53 | 4 % → 81 % | 2 % → 55 % | 21.0 / 21.0 s → 0.9 / 4.3 s | 1.4 → 1.8 | 20 % → 14 % | 2 % → 70 % | 0 % → 2 % | 98 % → 28 % |
| music | 10 dB | 53 | 17 % → 96 % | 15 % → 94 % | 21.0 / 21.0 s → 0.6 / 0.8 s | 3.6 → 0.1 | 28 % → 6 % | 19 % → 89 % | 0 % → 2 % | 81 % → 9 % |
| music | 5 dB | 54 | 11 % → 96 % | 7 % → 89 % | 21.0 / 21.0 s → 0.7 / 1.0 s | 4.8 → 0.2 | 30 % → 0 % | 17 % → 87 % | 0 % → 2 % | 83 % → 11 % |
| music | 0 dB | 53 | 15 % → 87 % | 8 % → 68 % | 21.0 / 21.0 s → 0.7 / 2.1 s | 4.1 → 0.3 | 33 % → 4 % | 17 % → 89 % | 0 % → 2 % | 83 % → 9 % |
| song | 10 dB | 53 | 62 % → 96 % | 62 % → 96 % | 0.3 / 21.0 s → 0.6 / 0.8 s | 1.0 → 0.1 | 20 % → 0 % | 62 % → 94 % | 2 % → 0 % | 36 % → 6 % |
| song | 5 dB | 54 | 20 % → 96 % | 20 % → 94 % | 21.0 / 21.0 s → 0.6 / 1.0 s | 1.3 → 0.6 | 20 % → 4 % | 22 % → 91 % | 0 % | 78 % → 9 % |
| song | 0 dB | 53 | 0 % → 92 % | 0 % → 89 % | 21.0 / 21.0 s → 0.6 / 0.9 s | 1.2 → 0.6 | 20 % → 2 % | 0 % → 83 % | 0 % → 4 % | 100 % → 13 % |
| talker | 10 dB | 53 | 68 % → 89 % | 64 % → 85 % | 0.4 / 21.0 s → 0.6 / 1.0 s | 3.9 → 1.0 | 34 % → 8 % | 68 % → 83 % | 0 % → 2 % | 32 % → 15 % |
| talker | 5 dB | 54 | 37 % → 89 % | 35 % → 78 % | 21.0 / 21.0 s → 0.7 / 1.5 s | 9.9 → 0.9 | 40 % → 10 % | 35 % → 87 % | 2 % | 63 % → 11 % |
| talker | 0 dB | 53 | 15 % → 70 % | 11 % → 53 % | 21.0 / 21.0 s → 0.9 / 2.3 s | 11.7 → 1.7 | 43 % → 6 % | 13 % → 49 % | 0 % → 11 % | 87 % → 40 % |

**Before**, loudness alone decided, and that failed in both ways. Music that begins, or is there when the call does, was louder than the
little noise the page expected, so it opened a turn, and a steady beat kept that turn open until the 18 seconds were up: "Hearing you", while his
question stood there. Once the page had learned the music as noise, a caller had to be three times as loud, and wasn't heard at all.

**After**, what is weakest is another person close by who talks as loudly as the caller. Nothing but the distance tells the two apart, and
at 0 dB there's little left of it. In a quiet room the end of a line is noticed 0.2 s later than before.

**Right, wrong, ask again** is about the words. A free recogniser on our own machine wrote them down. It stands in for Google's, which wasn't
asked, so it says which of two versions is better, and not how often Google will be right. "Wrong" is another number than was said, or a yes for a
no, before the server has looked at it. Of 21 such lines, 20 were in noise, and the page said so for each of them. 6 had made a yes of a "no"
or of a "Yes. No, wait.": four of them a plain one, which counts for nothing there, and two with a "send it", for which there's the second model.

In noise the server takes no plain "yes" for a read-back, and "yes, send it" and every number only if a second model hears the same. If that one
doesn't answer in time, a number counts as it was heard, for he reads every amount back before anything is sent. A yes doesn't
(`backend/app/loud.py`).

An iPhone turns the microphone up and down by itself, and a page can't switch that off. The same calls with a volume control of that kind in
front of the page:

| Around the caller | Caller above it | Heard whole | Ended in time | He is held up |
| --- | --- | --- | --- | --- |
| quiet |  | 63 % → 100 % | 63 % → 100 % | 0 % |
| low voice |  | 92 % → 98 % | 92 % → 98 % | 0 % |
| traffic | 10 dB | 13 % → 100 % | 13 % → 98 % | 34 % → 2 % |
| traffic | 5 dB | 2 % → 96 % | 2 % → 91 % | 27 % → 10 % |
| traffic | 0 dB | 0 % → 87 % | 0 % → 75 % | 24 % → 4 % |
| crowd | 10 dB | 23 % → 96 % | 23 % → 96 % | 20 % → 16 % |
| crowd | 5 dB | 7 % → 87 % | 7 % → 83 % | 20 % → 22 % |
| crowd | 0 dB | 0 % → 70 % | 0 % → 51 % | 20 % → 27 % |
| music | 10 dB | 11 % → 96 % | 11 % → 96 % | 41 % → 2 % |
| music | 5 dB | 2 % → 98 % | 2 % → 91 % | 36 % → 4 % |
| music | 0 dB | 4 % → 77 % | 4 % → 64 % | 34 % → 4 % |
| song | 10 dB | 17 % → 96 % | 17 % → 96 % | 24 % → 6 % |
| song | 5 dB | 2 % → 91 % | 2 % → 89 % | 24 % → 12 % |
| song | 0 dB | 0 % → 91 % | 0 % → 87 % | 22 % → 16 % |
| talker | 10 dB | 26 % → 91 % | 26 % → 89 % | 72 % → 16 % |
| talker | 5 dB | 26 % → 81 % | 24 % → 74 % | 56 % → 16 % |
| talker | 0 dB | 2 % → 55 % | 2 % → 45 % | 44 % → 24 % |

**Talking over him** in noise is still hard. Of 144 lines said over his voice, with music or a crowd as loud as the caller, 23 % came through whole
before and 50 % do now, with 5 dB less of it 21 % and 54 %, and with another talker 15 % and 25 %. In a quiet room it's 98 %, as before. Nobody
can cut in on his hello in a loud room yet: the networks are only just being fetched. And in a crowd he is held up about as often as before,
for the page believes an interruption sooner now. Whoever says "Hello?" in the first 0.4 s of a call isn't heard. He says hello then anyway.

**Without the networks** the page goes by loudness, as before: on a phone that is too slow for them, for the first seconds of a call, and if they
don't come through. Heard whole of the same lines, before and now (in a quiet room 94 % and 93 %, a low voice 85 % both times):

| Around the caller | 10 dB above it | 5 dB | 0 dB |
| --- | --- | --- | --- |
| traffic | 45 % → 60 % | 11 % → 31 % | 2 % → 6 % |
| crowd | 64 % → 62 % | 26 % → 15 % | 4 % |
| music | 17 % → 66 % | 11 % → 19 % | 15 % → 8 % |
| song | 62 % → 68 % | 20 % → 26 % | 0 % → 2 % |
| talker | 68 % → 62 % | 37 % → 43 % | 15 % → 21 % |

What no bench can show: what a phone's own noise suppression makes of loud music before the page hears any of it.

## Run it

```sh
python evals/loud-room/make_calls.py sounds.json calls --set test                       # Needs numpy, scipy and soundfile. With --gain, a volume control.
mkdir -p main && git archive 38b7988 frontend/src frontend/public | tar x -C main       # The page as it was before.
for part in 1 2 3 4; do PART=$part/4 node evals/loud-room/calls.ts calls after & done; wait
for part in 1 2 3 4; do PART=$part/4 node evals/loud-room/calls.ts calls before main/frontend & done; wait
python evals/loud-room/score.py calls before after                                      # Side by side. For the words: --texts before.json after.json
```

Take the two .bin files out of a copy of `frontend/src/listen`, and it runs without the networks.

`sounds.json` lists the recordings: `lines` (each line's kind, text, and the numbers and words that must be right; a sentence with a pause in it
is `half1` and `half2`, and `no2` is what is said over him), `clerk` (his lines), and for `tune` and `test` the `voices` (each line's file) and
`rooms` (each room's takes: file, start, seconds). What was set on `tune` is measured on `test`, which has other voices and other songs. We
looked at `test` several times on the way, and what went wrong there was then mended on `tune`.

## The second network

`teach.py` makes scenes of 40 seconds and teaches it on them, `about.ts` runs the first network over them, and `pack.py` makes the files that the
page loads. The one on the page learned from 1,872 scenes. 1,000 of them are like these, and 872 are from a version before, in which the caller
talked over him less often. Another one, taught from scratch with what is here, does about as well: in noise it hears 94 % of the lines whole
(the one on the page 92 %), ends 77 % of them in time (84 %), and he is held up as rarely (6 %).

## The sounds

None of them is in this repo, and all are free to use.

**The voices** of the callers and the clerk are free speech programs, 23 in all, of both sexes and with American, Canadian, Scottish, English and
Indian accents. They were trained on CMU ARCTIC, LJ Speech and other open recordings.

**Measured with** (`test`), and nothing was taught or set with them:

- "Swansong" by Josh Woodward (CC BY 3.0) and "Slow Motion Dream" by Steven M Bryant (CC BY 3.0).
- A dance track put together from the loops of Sonic Pi (CC0), "Vibe Ace" by Kevin MacLeod (CC BY 4.0), and "Beast of Insanity" from the game
  Nexuiz (Alientrap, GPL 2 or later).
- Crowds, a café, a bus and neighbours from MS-SNSD (CC0 and CC BY-SA 3.0), and two readers from LibriSpeech (CC BY 4.0). One street of MS-SNSD is in the
  lesson too, but with other minutes of it.

**Set with** (`tune`): "Australia" (CC BY 4.0) and "I Don't Know" (CC BY-SA 4.0) by Jenyfa Duncan, two tracks of Nexuiz, "Feelings" by Carlos Viola
Iborra (MIT), and other takes of MS-SNSD.

**Taught the second network**:

- Speech: the clean speech of MS-SNSD (CC BY 4.0, ODbL), Speech Commands (CC BY 4.0), and speech programs that aren't among the callers of `test`.
- Songs: the two by Jenyfa Duncan. And speech whose pitch was put on the notes of a scale, over the music below.
- Music: the soundtracks of the free games Endgame: Singularity by Max McCracken (CC BY-SA 3.0), HyperRogue by Shawn Parrotte, Will Savino and
  Lincoln Domina (CC BY-SA 3.0), and Nexuiz (Alientrap, GPL 2 or later). From Frets on Fire the songs of Muldjord by El Senator (CC BY-SA 3.0)
  and of Carlos Viola Iborra (MIT).
- Noise: the training set of MS-SNSD (CC0 and CC BY-SA 3.0).

Its 11,000 weights hold none of these sounds.

# He didn't finish his lines

The clerk stopped in the middle of his sentences, in a quiet room too. This bench provokes every way we could find in which one of his
lines ends early, and says how often it happens. Nobody speaks on these calls, so whatever stops him is a fault.

`lines.ts` runs the page's own call code in the made-up browser of [evals/loud-room](../loud-room/README.md). `phones.py` makes what a
phone's echo canceller leaves of his voice, with a real canceller. `phone_line.py` is a weak connection between two network rooms of one
Linux machine, with the kernel's own TCP at both ends, and `in_a_browser.cjs` makes a call over it in a real browser.

## Before and after, on 25 December 2026

30 lines of each kind. "Broken off": how often in a minute of his voice he fell silent for more than a tenth of a second, and for how long.

| What is going on | Said without a break | Broken off, times a minute |
| --- | --- | --- |
| Nothing, a quiet room | 100 % | none |
| The same, volume turned up | 100 % | none |
| Soft breathing into a headset, volume turned up | 53 % → 100 % | 8.3 for 1.2 s → none |
| Breathing into a headset | 100 % | none |
| The same, volume turned up | 43 % → 100 % | 9.5 for 1.3 s → none |
| A cable on a shirt, softly | 100 % → 93 % | none → 0.8 for 1.0 s |
| A cable on a shirt | 43 % → 97 % | 10.0 for 1.1 s → 0.4 for 0.9 s |
| Typing | 97 % → 100 % | 0.4 for 4.3 s → none |
| A chair | 67 % → 100 % | 6.2 for 2.7 s → none |
| A door | 90 % → 100 % | 1.2 for 1.8 s → none |
| Somebody eats | 83 % → 90 % | 2.1 for 3.0 s → 1.2 for 2.9 s |
| A living room | 97 % → 100 % | 0.4 for 1.8 s → none |
| His own echo, steady | 100 % | none |
| His own echo, let through now and then | 60 % → 100 % | 6.2 for 0.8 s → none |
| The same, over a steady one | 80 % → 100 % | 2.5 for 0.8 s → none |
| Loudspeaker, the canceller works | 100 % | none |
| Loudspeaker, driven hard | 83 % → 100 % | 2.1 for 0.8 s → none |
| The same, volume turned up | 80 % → 100 % | 2.5 for 0.8 s → none |
| Loudspeaker, the phone is moved about | 70 % → 100 % | 3.7 for 0.8 s → none |
| Loudspeaker, no canceller at all | 100 % → 97 % | none → 0.4 for 0.9 s |
| Music, 10 dB under a caller's voice | 80 % → 100 % | 2.5 for 16.7 s → none |
| A song | 80 % → 93 % | 2.5 for 2.9 s → 1.2 for 1.2 s |
| Somebody else talks | 73 % → 100 % | 4.6 for 5.4 s → none |
| His own echo, and a page that is busy at times | 87 % → 100 % | 1.7 for 0.9 s → none |

"Loudspeaker" is a phone on its loudspeaker with an echo canceller. "Volume turned up": the phone raises a quiet microphone by itself, and
the breath of whoever holds it with it. Two rows got a little worse: a cable that rubs so softly that it was under the old limit, and a
phone without any echo canceller, where he can stop once at a word of his own.

And whole calls in a real browser, with our real server and real TCP between them, and the microphone open in a silent room, on a line that is
late, loses packets or is thin:

| The line | Before: holes in his voice | He says hello after | Now | He says hello after |
| --- | --- | --- | --- | --- |
| 50 ms there and back, 4 Mbit/s | none | 1.3, 1.4, 1.3 s | none | 0.7, 0.7, 0.7 s |
| 300 ms, 2 % of the packets are lost | 61, 55, 43 (11.1, 7.7, 9.7 s in all) | 5.8, 4.6, 3.2 s | none, three times | 1.4, 1.1, 1.1 s |
| The same, and nothing at all for up to 2.5 s at times | 48, 13, 46 (13.2, 1.9, 7.6 s) | 7.8, 3.2, 6.2 s | none, three times | 2.5, 2.1, 1.2 s |
| 120 ms, 330 kbit/s | the page hung up before he was heard, three times | | none, twice | 2.0, 2.0 s |
| 120 ms, 180 kbit/s | the page hung up before he was heard, three times | | none, twice | 1.4, 1.3 s |

Each is one call with four lines, 28 seconds of his voice, begun four seconds after the page had loaded. The first numbers in this table were taken
without a microphone, because the test had opened the page under an address for which a browser gives none.

**What listens in a loud room is a quarter of a megabyte, and it comes during the call.** The same calls without those files and with them, three each:

| The line | Holes without them | Holes with them |
| --- | --- | --- |
| 300 ms, 2 % lost, 1.5 Mbit/s | none | none |
| 200 ms, 750 kbit/s | none | none |
| 120 ms, 500 kbit/s | none | none |
| 120 ms, 330 kbit/s | none | none, but once the connection was lost for a moment |
| 120 ms, 250 kbit/s | none | 1, 0, 1 (0.4, 0, 0.9 s) |
| 120 ms, 180 kbit/s | 4, 4, 5 (8.2, 8.7, 8.5 s) | 6, 5, 4 (10.3, 14.1, 8.3 s) |

So they come only where the page itself or his hello arrived at 45 kB a second or more. In the 27 calls on lines of 500 kbit/s and more that was
always so, and in the 9 on thinner ones never.

## Proven

1. **His own voice.** Now and then a phone's echo canceller lets a scrap of it through, as loud as a caller. Four frames of that, a sixth of a
   second, stopped him. The scrap was then written down as some word or other ("Hello.", "$100.", "Wonderful."), and because that wasn't one
   of his, the server took it for the caller's and threw the rest of his line away: 16 of 21 times, with a free recogniser in Google's place.
2. **Small sounds.** A breath into a headset, a cable on a shirt, a chair: each stopped him for a second or more. With breathing he was
   broken off 8 to 10 times in a minute of his voice.
3. **"Hello?"** Whoever hears him fall silent says something, and that ended the line for good.
4. **A voice cut short at its source.** A stream that ended early and said it was finished was kept, and every later caller heard half the line.
   One that failed or stalled for four seconds left the rest unsaid.
5. **A weak connection.** His voice came as plain sound, 384 kbit/s, and nothing was put by, so on a line that carries less there was a hole
   after every quarter of a second. A line made before came as one message of 300 KB: silence until all of it was there, and at times the page
   took the line for dead meanwhile and hung up.
6. **Smaller ones.** "Yeah" or "thank you" from somebody who listens; a word said while he was still thinking; "mhm" in his last two seconds; a
   page that was busy and compared his voice with the wrong moment; a microphone closed by the server while he was held, which left him held
   for good; a "played" that came late and counted for his next line.

## What mends it

- Something heard over him only makes him quieter (`frontend/src/listen/over.ts`). What fades with him was himself. What goes on as loud as it
  was is the caller, and stops him half a second after they began, instead of a sixth. A short word is written down while he goes on, and
  "stop", "no" or "wait" still stop him. A pause as in "No ... wait" doesn't tear their words in two. Whatever is still open when he has finished
  is the caller's turn, from their first word.
- If the server says that it was nobody, the page knows that he can be that loud, and the same word doesn't stop him again.
- The networks of the loud room know a voice from a breath. Until they are there, a sound over him needs a pitch.
- A line made before goes out in pieces of a fifth of a second. He begins when a third of a second of him is there, and after a hole he waits for a
  little more, so there is one pause instead of a stutter.
- A voice that breaks off takes the line up again from the sentence it was in, and a sound too short for its line is never kept
  (`backend/app/whole_voice.py`).
- The microphone has a sound context of its own, at the 16 kHz that is needed. By WebKit's source all contexts of one rate share an output, and a
  worklet in one of them moves it to a thread that isn't a real-time one, his voice with it.
- A smaller sound for a weak line, and a connection that comes back, are the line's own part and not in this folder.

And a yes only counts for what he has just read out: not from before, not from a scrap of sound over his last words, and not after a
correction that couldn't be made out (`backend/app/session.py`).

## Ruled out

The room's own hiss, however far the phone turns it up. A steady echo. The server being too busy. A line that is stopped and goes on again
losing words: he only says up to a second of it twice. The silent switch.

## What only a phone in somebody's hand can show

How often its own canceller lets him through. Whether his voice crackles or gets quieter while the microphone is open (open reports for
some versions of iOS). What a call, an alarm or a Bluetooth headset does to a line.

So the page keeps a record of each line: how much came, how much was heard, what stopped it, how loud the microphone was and how loud it had to
be, what the phone said of its sound, and where the connection was too slow. After a call it stands under "How his voice came through" on the
start page, with a button to copy it. The server keeps the same numbers with the call (`heard` in the event log) and writes one line for each into
its own log. There's no word of the call in it.

## Run it

```sh
python evals/loud-room/make_calls.py sounds.json calls        # For the clerk's lines.
mkdir -p sounds/rooms && cp -r calls/clerk sounds/            # And 48 kHz floats in sounds/rooms: typing.f32, chair, door, munching,
python evals/whole-lines/phones.py sounds                     # livingroom, music, song and talker.
for part in 1 2 3 4; do PART=$part/4 node evals/whole-lines/lines.ts sounds after & done; wait
mkdir main && git archive 38b7988 frontend/src frontend/public | tar x -C main
for part in 1 2 3 4; do PART=$part/4 DESK=before node evals/whole-lines/lines.ts sounds before main/frontend & done; wait
python evals/whole-lines/table.py before after                # All kinds, also on a made-up line without TCP.
```

`ONLY="cable|chair"` runs only these. The clerk is a free speech program here, and the chair, the door and the rest are from MS-SNSD (CC0).

The calls over a weak line need Linux, root and Playwright, and something that stands in for Google in the desk's room:

```sh
python evals/whole-lines/phone_line.py --late 60 --loss 0 --kbits 330 &       # Or: --late 150 --loss 0.02 --kbits 4000 --gaps 8,0.5,2.5
ip netns exec desk <the server, on 10.77.0.1:8000>
ip netns exec phone node evals/whole-lines/in_a_browser.cjs http://10.77.0.1:8000/ "My ID is CUST-1001 and the last four is 4412" \
  "Send 50 dollars to Maria Gonzalez in Panama" "Yes, send it."
```

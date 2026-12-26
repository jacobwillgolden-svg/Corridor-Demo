# Corridor

Corridor is an AI payments clerk you talk or type to. You say what you want to send, abroad in dollars or in crypto to
someone you know. The clerk picks the most reliable way to send it and catches slips, such as an extra zero.

**The AI talks. Code decides.** The model can only ask for one of six tools: check the caller, quote, prepare, send or
swap, look up a payment, and hand over to a person. Our code answers each request and can refuse it. Nothing moves
without a read-back and a clear yes from the caller, and a guard reads every sentence before it is said. If a sentence
gives a fee, price, time, balance or status that no tool gave, the guard stops it. The guard is a safety net, not a proof:
it checks wording it knows, so it will miss some phrasings. The tools' own rules are what stop money moving.

**Who is calling comes first.** Until the customer ID and the last four digits of the phone match, the clerk knows
nothing about any account: no limit, balance, contact, bank or past payment, nor whether an ID exists. What the caller
asked for is kept, and once he knows who they are he says at once, before a price, if it's over their limit. The price
itself is the same for everybody, so he may tell it to anyone who asks what it costs.

Everything is simulated. The company, customers, balances and transfers are made up, and no real money or crypto moves.
Quotes may use real market rates.

## What runs where

| Part | What it does |
| --- | --- |
| Browser | Microphone, speaker and the call screen. |
| [Hermes Agent](https://github.com/NousResearch/hermes-agent) | The agent harness that runs the model and its six tools. |
| Gemini Transcribe | Turns the caller's voice into words. |
| Gemini 3.8 Flash | Writes the clerk's replies. |
| Gemini Flash TTS | Speaks them in the prebuilt Umbriel voice. |
| Our code (`backend/app`) | Payment rules, quotes, the guard and the daily limits. |

**In a loud room** the page has to know who is talking to it. Loudness doesn't say: a song is loud too. So two small networks
run on the phone itself, in a thread of their own. The first knows speech from other sounds, and the second, which we taught with
made-up calls, knows the voice close to the microphone from a singer or the next table. Together they are a quarter of a megabyte, and
they are fetched while the clerk says hello. Until they are there, or on a line or a phone that is too slow for them, the page goes by loudness. When it's
loud, a "yeah" that would send money has to be a whole "yes, send it", because songs say yeah too, and a second model has to hear it as well.
It listens to every number again too, and if the two differ, he asks. If the clerk can't make it out, he says so once and the page offers
typing. The code is in `frontend/src/listen` and `backend/app/loud.py`, and [evals/loud-room](evals/loud-room/README.md) has the measurements.

**He finishes his lines.** A scrap of his own voice in the microphone, a breath or a chair only makes him quieter for a moment. Whoever goes
on talking stops him. After a call the start page shows how each of his lines came through and what stopped it, in numbers and without a word
of the call. [evals/whole-lines](evals/whole-lines/README.md) says what used to cut him off.

One sentence takes this path, with our code in bold: microphone → speech to text → **our record of the caller's words** →
the model, which may ask for one of **the six tools** → **the guard** → text to speech → speaker. A yes is checked against
our record, not taken from the model.

When Gemini can't be reached, a plain script answers in its place. It uses the same tools and the same rules, and its
replies appear as text.

## Run it locally

You need Python 3.11 to 3.14, [uv](https://docs.astral.sh/uv/), Node 22.18 or later, and a checkout of Hermes Agent at
commit `364f658` (the one the Dockerfile uses).

```sh
git clone https://github.com/NousResearch/hermes-agent hermes/src
git -C hermes/src checkout 364f6582025d4c9c85690e1030924699f175b02d
cd hermes/src && uv sync --frozen --no-dev --no-install-project && cd ../..
# Only for tracing, and for the tests of it:
uv pip install --no-deps --python hermes/src/.venv/bin/python -r backend/requirements-tracing.txt

cp .env.example .env                          # Leave GEMINI_API_KEY empty to run without Gemini.
cd frontend && npm ci && npm run build && cd ..
hermes/src/.venv/bin/python -m uvicorn app.door:app --app-dir backend --port 8000
```

Then open http://127.0.0.1:8000. With no Gemini key the clerk runs on the script and a local fake of Gemini, so the
whole call works offline. For frontend work, `npm run dev` in `frontend/` proxies `/ws` and `/api` to port 8000.

## On a weak connection

Many people open this page on a phone with two bars of signal, so it's built for that first.

**The page comes in the order it's needed.** The server's first answer is 7 kB. It holds the words, the look and a button that
works. Next comes what a call needs, 13 kB more, so a call can be started before the rest of the page is there, and it goes on
in it. Then come the rest of the first screen, the fonts and a still picture of the clerk. The sections below and the 3D scenes
wait until the first screen is done.

**A weak connection gets less, and still sees everything.** The page judges the connection by how its own files came
(`frontend/src/ui/room.ts`). On a weak one a still picture stands in each scene's place until there's room for the scene. The coins
in the wallet and on the price card stay pictures of 2 to 5 kB, and during a call nothing else is fetched. The two networks for a loud
room are the exception, and they come only if the clerk's hello arrived at 45 kB a second or more: then his voice stays whole beside
them. On a very weak one, or with the data saver on, the picture stays, and the page does without the networks.

**The call survives a gap.** When the connection breaks, on the way from Wi-Fi to 4G or while the phone sleeps, the page comes
back to the same call on a new one, with a key that only the two of them know. Both ends count their messages and send again
what the other hasn't had. So a yes arrives once, and nobody has to say again who they are. The page says in a few words that
the clerk can't be reached just now, and he waits 45 seconds. The code is in `frontend/src/line.ts` and
`backend/app/transport/browser.py`.

**The sound gets smaller.** On a weak line it's a quarter of its size, both ways. When even that is too much, the call goes on
in writing.

**Nobody waits for the server to wake up.** Loading the desk takes seconds. A small front door (`backend/app/door.py`) sends the
page at once, and only a call waits for the desk.

Measured at 1.5 Mbit/s with 300 ms there and back and 2% of the packets lost, on a slowed processor, in Chromium and WebKit.
Each number is the middle of five runs:

| | Before | Now |
| --- | --- | --- |
| Words to read and a button that answers, first visit | 6 s, at worst 15 s | 1.5 s |
| The same on a second visit | 2 to 4 s | 1 s |
| Loaded by then, first visit | 420 to 510 kB | 12 to 17 kB |
| Loaded in all, with the 3D scene | 740 kB | 330 kB |
| From the tap to his first word | 5 s, at worst 11 s | 2 to 3 s, at worst 6 s |

`npm run test:page` keeps it that way. It fails when a part of the page gets heavier than its budget, when a scene, a picture or
a font is asked for before a call can be made, or when anything else is fetched during a call on a weak line
(`frontend/test/page/budget.test.ts`).

**To add a small 3D model**, give `<Scene>` (`frontend/src/ui/Scene.tsx`) a still picture and the function that draws the model.
It shows the picture first, and fetches the model when there's room for it. The box around it needs a size:

```tsx
const { ref, near } = useNear<HTMLDivElement>();
<div ref={ref} className="coin">
  <Scene near={near} still={{ phone: [coinAvif, coinWebp] }} scene={() => import("./coin").then((found) => found.drawCoin)} />
</div>
```

`drawCoin` gets a canvas and gives back an object with `dispose()`. Three tools make the files that go with the scenes:
`tools/stills.mjs` photographs them, `tools/models.ts` works out the small files of the globes and the paper block, and
`tools/fonts.py` cuts the fonts down to the letters that are used. The coins of the wallet and the price card are made in Blender, by
the scripts in `tools/coins`.

## How a call is traced

With an agent on the phone, the question afterwards is usually "why did he say that?" Each call can be sent to
[Langfuse](https://langfuse.com) as one trace that answers it, with one step for each turn:

- what the caller said, what the clerk said, and how long the caller waited for the answer;
- who answered: the model, the script or a fixed line, and which rule decided that;
- each request to the model, with its raw answer, tokens and an estimated cost;
- each tool, with its arguments, result, duration and, when it refused, the reason;
- what the guard or the script replaced: the sentence before, the one after, and why;
- how the call ended, and what it moved.

**A call doesn't wait for it.** During a call the code only adds notes to a list in memory. When the call is over, a
background thread builds the trace, masks it and hands it to the Langfuse SDK. The tests run calls against a stand-in
for Langfuse that hangs, refuses (401, 403, 429, 500) or isn't there, and the calls still finish and send their transfer.
The price of this design: a trace shows up after the call, not during it, and it's lost if the server crashes first.

**Visitors are told.** Before a call can start, the page says that its text is stored with Langfuse, an outside service. Before a trace leaves the server, code
masks what looks like a card number, phone number, e-mail address, IP address or key. The visitor's address isn't
in the notes at all. Masking works on patterns: it can't recognise a real name, and it can miss an unusual spelling, which is why
the page asks for made-up details.

**What it uses.** Langfuse counts one unit for a trace and one for each step in it. A ten-turn call that ends in a transfer
is 26 units, and the shortest one is 14 (counted in the tests, with a stand-in for the model, so real calls will differ).
At 26, the free plan's 50,000 units a month hold about 1,900 calls. `LANGFUSE_SAMPLE_RATE` traces only a share of them.

**Why not the ready-made plugin.** Hermes has an official Langfuse plugin. It makes one trace for each turn and sees only
what goes through Hermes. Here the greeting, the guard, the fixed lines and some of the checks are outside it, and those are
often the reason for an answer. So this uses Langfuse's Python SDK, and takes tokens and times from the hooks Hermes offers
to plugins. The code is in `backend/app/tracing.py`.

Not covered: the cost of speech to text and of the voice. The model's cost is an estimate from Hermes' price list.

## Settings

All settings are environment variables. `.env.example` lists the common ones.

| Variable | Default | Meaning |
| --- | --- | --- |
| `GEMINI_API_KEY` | empty | Without it, calls use the script. |
| `FAKE_MODEL` | off | `1` forces the local fake even when a key is set, and fixed demo rates with it. |
| `LIVE_RATES` | on | `0` uses fixed demo rates and makes no rate requests. |
| `LIVE_MINUTES_PER_DAY` | 60 | Minutes of live Gemini calls a day, for all visitors together. |
| `MAX_LIVE_CALLS` / `MAX_CALLS` | 2 / 12 | Calls at once, live and in total. Each visitor has one live call at a time. |
| `FREE_TALK_SECONDS_PER_DAY` / `_EACH` | 600 / 120 | Speech-to-text seconds a day on scripted calls, in total and per visitor. |
| `CALL_SECONDS` | 300 | Length of one call. |
| `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` | empty | Traces calls in Langfuse. Off unless both are set. |
| `LANGFUSE_BASE_URL` | empty | The Langfuse region or server, such as `https://us.cloud.langfuse.com`. Without it nothing is sent. |
| `LANGFUSE_SAMPLE_RATE` | 1 | Share of calls that is traced, from 0 to 1. |
| `DATABASE_PATH` | `corridor.db` | Call log. Daily counts are kept next to it, so a restart doesn't reset them. |
| `SAID_DIR` | empty | Folder where lines the voice has made are kept. Without it only the latest 60 are, until the next restart. |

The call and talk limits restart at midnight UTC. The count of Google voice requests follows Google's own day, which
restarts at midnight Pacific time: 100 lines for each voice model on our account. A line that is kept in `SAID_DIR` costs
nothing the next time. The clerk's fixed lines are made for it while nobody is calling (`app/stock.py`). Once the day is used
up, he still says the kept lines, writes the rest, and the page tells the caller when his voice is back.

## Tests

```sh
uv pip install --python hermes/src/.venv/bin/python pytest pytest-asyncio   # Once.
(cd backend && ../hermes/src/.venv/bin/python -m pytest -q)
(cd frontend && npm test && npm run typecheck)
```

`npm run test:page` opens the built page in a real browser. It needs Playwright, which the page itself doesn't:

```sh
cd frontend
npm install --no-save playwright && npx playwright install chromium webkit   # Once.
BROWSERS=chromium,webkit npm run test:page
```

The tests make no network requests. Gemini, speech and rates are all faked.

## Deploying

The Dockerfile builds the page and the server into one image. It expects a volume at `/data` for the call log and the
daily counts. Set `GEMINI_API_KEY` as a secret on the host, never in the repo.

## Credits

With thanks to [The Sovereign Chain](https://thesovereignchain.com/), whose work on cross-border payments inspired this
project. The walkthrough of the five checks is inspired by CorgiMix's AttuneDH. Country outlines are from Natural Earth
(public domain). Rates come from [Frankfurter](https://frankfurter.dev), one a day. For bitcoin and ether that's its average of
[Coin Metrics](https://coinmetrics.io/community-network-data/) ([CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)),
the Swiss Federal Tax Administration and the Japanese association JVCEA, and mostly from the day before. USDT and USDC have a made-up
price near a dollar: their only source there is for non-commercial use.

The network that tells speech from other sounds is free software and not ours: its makers and their licence are in
[speech-LICENSE.txt](frontend/public/listen/speech-LICENSE.txt).

The marks on the coins are from [cryptocurrency-icons](https://github.com/spothq/cryptocurrency-icons) (CC0 1.0). They only name the
coins; no partnership is meant.

## License

All rights reserved: you may read the code and run it locally to evaluate it. See [LICENSE](LICENSE). The fonts
(IBM Plex Mono, Inter) are under the SIL Open Font License; their licenses are in `frontend/public/fonts/`.

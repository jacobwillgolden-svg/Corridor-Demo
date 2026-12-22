# Corridor demo

Corridor is a payments clerk you talk to. You say what you want to send, abroad in dollars or in crypto to someone
you know. The clerk picks the most reliable way to send it and catches slips, such as an extra zero.

**The AI talks. Code decides.** The model can only ask for one of six tools: check the caller, quote, prepare, send or
swap, look up a payment, and hand over to a person. Our code answers each request and can refuse it. Nothing moves
without a read-back and a clear yes from the caller, and a guard reads every sentence before it is said. If a sentence
gives a fee, price, time, balance or status that no tool gave, the guard stops it. The guard is a safety net, not a proof:
it checks wording it knows, so it will miss some phrasings. The tools' own rules are what stop money moving.

Everything is simulated. The company, customers, balances and transfers are made up, and no real money or crypto moves.
Quotes may use live market rates.

## What runs where

| Part | What it does |
| --- | --- |
| Browser | Microphone, speaker and the call screen. |
| [Hermes Agent](https://github.com/NousResearch/hermes-agent) | The agent harness that runs the model and its six tools. |
| Gemini 3.8 Flash | Writes the clerk's replies. |
| Gemini Flash TTS | Speaks them in the prebuilt Umbriel voice. |
| Our code (`backend/app`) | Payment rules, quotes, the guard and the daily limits. |

When Gemini can't be reached, a plain script answers in its place. It uses the same tools and the same rules, and its
replies appear as text.

## Run it locally

You need Python 3.11 or later, Node 22 and a checkout of Hermes Agent at commit `364f658` (the one the Dockerfile
uses).

```sh
git clone https://github.com/NousResearch/hermes-agent hermes/src
git -C hermes/src checkout 364f6582025d4c9c85690e1030924699f175b02d
cd hermes/src && uv sync --frozen --no-dev --no-install-project && cd ../..

cp .env.example .env                          # Leave GEMINI_API_KEY empty to run without Gemini.
cd frontend && npm ci && npm run build && cd ..
hermes/src/.venv/bin/python -m uvicorn app.main:app --app-dir backend --port 8000
```

Then open http://127.0.0.1:8000. With no Gemini key the clerk runs on the script and a local fake of Gemini, so the
whole call works offline. For frontend work, `npm run dev` in `frontend/` proxies `/ws` and `/api` to port 8000.

## Settings

All settings are environment variables. `.env.example` lists the common ones.

| Variable | Default | Meaning |
| --- | --- | --- |
| `GEMINI_API_KEY` | empty | Without it, calls use the script. |
| `FAKE_MODEL` | off | `1` forces the local fake even when a key is set. |
| `LIVE_RATES` | on | `0` uses fixed demo rates and makes no rate requests. |
| `LIVE_MINUTES_PER_DAY` | 60 | Minutes of live Gemini calls a day, for all visitors together. |
| `MAX_LIVE_CALLS` / `MAX_CALLS` | 2 / 12 | Calls at once, live and in total. |
| `FREE_TALK_SECONDS_PER_DAY` / `_EACH` | 600 / 120 | Speech-to-text seconds a day on scripted calls, in total and per visitor. |
| `CALL_SECONDS` | 300 | Length of one call. |
| `DATABASE_PATH` | `corridor.db` | Call log. Daily counts are kept next to it, so a restart doesn't reset them. |
| `CALL_VOICE` | `google` | `kokoro` is for automated browser tests only (see below). |

The call and talk limits restart at midnight UTC. The count of Google voice requests follows Google's own day, which
restarts at midnight Pacific time.

## Tests

```sh
cd backend && FAKE_MODEL=1 LIVE_RATES=0 HERMES_SRC=../hermes/src python -m pytest -q
cd frontend && npm test && npm run typecheck
```

The tests make no network requests. Gemini, speech and rates are all faked.

### Kokoro, for browser tests only

`CALL_VOICE=kokoro` makes the server speak with Kokoro, an open speech model that runs on the processor. It exists so
automated browser tests can hear a voice without spending Gemini requests. It is not used on the public site and is not
in the Docker image. To use it, install `onnxruntime`, `numpy`, `phonemizer` and `espeakng-loader`, and put
`kokoro.onnx` and `voices.bin` from [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx/releases) in the folder
named by `OWN_VOICE_DIR` (default `voice/`).

## Deploying

The Dockerfile builds the page and the server into one image. It expects a volume at `/data` for the call log and the
daily counts. Set `GEMINI_API_KEY` as a secret on the host, never in the repo.

## Credits

Inspired by [The Sovereign Chain](https://thesovereignchain.com/). What the clerk says about coins and networks is
written in our own words; no text from that site is used. The walkthrough of the five checks is inspired by
CorgiMix's AttuneDH. Country outlines are from Natural Earth (public domain).

## License

All rights reserved: you may read the code and run it locally to evaluate it. See [LICENSE](LICENSE). The fonts
(IBM Plex Mono, Inter) are under the SIL Open Font License; their licenses are in `frontend/public/fonts/`.

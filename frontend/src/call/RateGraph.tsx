import { useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type PointerEvent } from "react";
import {
  dayText,
  graphOf,
  graphWords,
  MONTH,
  nearest,
  parseRateDetail,
  POLL_MS,
  rangesOf,
  stoppedOn,
  valueText,
  weekdayText,
  type RateDetail,
} from "../rates";

const RETRY_MS = 5_000; // Sooner than the next regular time, while there is nothing to see.
const COMING_MS = 1_000; // The server has asked for the history already.
const LATE_MS = 10_000; // No answer by then is none.
const HOLD_MS = 90; // A finger that rests this long sees the day under it.
const SIDEWAYS_PX = 8; // From here on it's the graph's, no longer the page's. A thumb that swipes up can begin with less, and Safari scrolls from 10.
const PILL_PX = 42; // The value and its distance to the graph and to the edge of the window.
const TICK_MS = 8; // On Android. Safari gives a page no way to do it.

async function ask(code: string, days: number, gone: AbortSignal): Promise<RateDetail | null> {
  const request = new AbortController();
  const stop = () => request.abort();
  const timer = window.setTimeout(stop, LATE_MS);
  gone.addEventListener("abort", stop);
  try {
    const answer = await fetch(`/api/rates/${encodeURIComponent(code)}${days > MONTH ? "?days=365" : ""}`, { cache: "no-store", signal: request.signal });
    const found = answer.ok ? parseRateDetail(await answer.json()) : null;
    return found?.code === code ? found : null;
  } catch {
    return null; // The price on the card is locked, and stands without it.
  } finally {
    window.clearTimeout(timer);
  }
}

/** The rate now and its last month, again and again while the price is open. Undefined until there is an answer, null when none came. */
export function useRates(code: string, open: boolean): RateDetail | null | undefined {
  const [got, setGot] = useState<{ code: string; detail: RateDetail | null }>();
  const here = useRef(""); // Whose rates have come.
  useEffect(() => {
    // A yes can be quicker than the rates, and a card can open with the price already in a person's hands. The graph still belongs there.
    if (!code || code === "USD" || (!open && here.current === code)) return;
    let timer = 0;
    const gone = new AbortController();
    async function load() {
      const detail = await ask(code, MONTH, gone.signal);
      if (gone.signal.aborted) return;
      if (detail?.history_coming) {
        timer = window.setTimeout(load, COMING_MS);
        return;
      }
      // One that is missed leaves what there was.
      if (detail || here.current !== code) {
        here.current = detail ? code : "";
        setGot({ code, detail });
      }
      if (open || !detail) timer = window.setTimeout(load, detail ? POLL_MS : RETRY_MS);
    }
    void load();
    return () => {
      window.clearTimeout(timer);
      gone.abort();
    };
  }, [code, open]);
  return got?.code === code ? got.detail : undefined;
}

/** The rate over the last month, week or year. A finger, the mouse or the arrow keys pick a day; let go, and it's back at today. */
export function RateGraph({ code, detail }: { code: string; detail: RateDetail | null | undefined }) {
  const plot = useRef<HTMLDivElement>(null);
  const finger = useRef<{ id: number; x: number; y: number; ours: boolean; timer: number } | null>(null);
  const felt = useRef(""); // The last day, or month of a year, that the finger felt.
  const [days, setDays] = useState<number>(MONTH);
  const [year, setYear] = useState<RateDetail | null>(); // As above: undefined until there is an answer, null when none came.
  const [at, setAt] = useState<number | null>(null); // The day that is picked. None: today.

  // Twelve months of it come only when somebody wants them.
  useEffect(() => {
    if (days <= MONTH || year !== undefined) return;
    const gone = new AbortController();
    void ask(code, days, gone.signal).then((found) => {
      if (gone.signal.aborted) return;
      setYear(found && found.history_days > MONTH ? found : null);
      setAt(null); // It was a day of the month.
    });
    return () => gone.abort();
  }, [code, days, year]);

  function goBack(back: number) {
    setDays(back);
    setYear((before) => before ?? undefined); // One that didn't come is asked for again.
  }

  const today = detail?.timestamp.slice(0, 10) ?? "";
  const coming = days > MONTH && year === undefined; // The month stands there until then.
  const from = days > MONTH && !coming ? year : detail;
  const graph = useMemo(
    () => (detail && from ? graphOf(from.series, detail.mid, today, coming ? MONTH : days) : null),
    [detail, from, days, coming, today],
  );
  const ranges = rangesOf(detail ?? null);
  const last = graph ? graph.points.length - 1 : 0;
  const point = graph?.points[Math.min(at ?? last, last)];

  // The value stays in the window, also when the head of the graph is above it.
  useLayoutEffect(() => {
    if (at !== null) plot.current!.style.setProperty("--lower", `${Math.max(0, PILL_PX - plot.current!.getBoundingClientRect().top)}px`);
  }, [at]);

  // Once it goes along the graph, the finger may wander up and down without scrolling the page.
  useEffect(() => {
    const element = plot.current;
    const stay = (event: TouchEvent) => {
      if (finger.current?.ours && event.cancelable) event.preventDefault();
    };
    element?.addEventListener("touchmove", stay, { passive: false });
    return () => element?.removeEventListener("touchmove", stay);
  }, []);

  function pick(clientX: number, touch: boolean) {
    if (!graph || !plot.current) return;
    const { left, width } = plot.current.getBoundingClientRect();
    const next = nearest(graph.points, ((clientX - left) / width) * 100);
    const notch = days > MONTH ? graph.points[next].date.slice(0, 7) : graph.points[next].date;
    if (touch && felt.current && felt.current !== notch) navigator.vibrate?.(TICK_MS);
    felt.current = notch;
    setAt(next);
  }

  function letGo({ pointerType, pointerId }: PointerEvent) {
    if (pointerType === "mouse" ? finger.current : finger.current?.id !== pointerId) return; // Another one, and the finger is still there.
    window.clearTimeout(finger.current?.timer);
    finger.current = null;
    felt.current = "";
    setAt(null);
  }

  function down({ pointerType, pointerId: id, clientX: x, clientY: y, isPrimary }: PointerEvent) {
    if (pointerType === "mouse" || (finger.current && !isPrimary)) return;
    window.clearTimeout(finger.current?.timer);
    finger.current = { id, x, y, ours: false, timer: window.setTimeout(() => pick(x, true), HOLD_MS) };
  }

  function move({ pointerType, pointerId, clientX: x, clientY: y }: PointerEvent) {
    if (pointerType === "mouse") return pick(x, false);
    const touch = finger.current;
    if (touch?.id !== pointerId) return;
    const across = Math.abs(x - touch.x);
    if (!touch.ours && across >= SIDEWAYS_PX && across > Math.abs(y - touch.y)) {
      touch.ours = true;
      window.clearTimeout(touch.timer);
    }
    if (touch.ours || at !== null) pick(x, true); // Once a value is there, it follows from the first pixel. Up and down are still the page's.
  }

  return (
    <div className={`quote-chart${at === null ? "" : " picking"}${coming ? " coming" : ""}`} aria-busy={detail === undefined || coming}>
      {ranges.length ? (
        <div className="rate-ranges" role="group" aria-label="How far back">
          {ranges.map(({ days: back, name }) => (
            <button key={name} type="button" aria-pressed={days === back} onClick={() => goBack(back)}>
              {name}
            </button>
          ))}
        </div>
      ) : (
        <div className="rate-ranges">{detail?.series_source === "simulated" ? <span>Simulated history</span> : null}</div>
      )}
      <div
        className="rate-plot"
        ref={plot}
        style={point ? ({ "--x": point.x, "--y": point.y } as CSSProperties) : undefined}
        onPointerDown={down}
        onPointerMove={move}
        onPointerUp={letGo}
        onPointerCancel={letGo}
        onPointerLeave={letGo}
      >
        {from === null ? null : (
          <>
            <i className="rate-rule" />
            <i className="rate-rule" />
            <i className="rate-rule" />
          </>
        )}
        {graph && point && detail ? (
          <>
            <svg className="rate-after" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
              <path d={graph.path} />
            </svg>
            <svg className="rate-line" viewBox="0 0 100 100" preserveAspectRatio="none" role="img" aria-label={graphWords(graph, detail)}>
              <path d={graph.path} />
            </svg>
            <i className="rate-needle" />
            <i className="rate-dot" />
            {at === null ? null : (
              <p className="rate-pill" aria-hidden="true">
                <strong>{valueText(point.rate, detail)}</strong> {weekdayText(point.date, today)}
              </p>
            )}
            {/* No step: the arrow keys go by a day all the same, and a swipe of a screen reader by a twentieth. */}
            <input
              type="range"
              min={0}
              max={last}
              value={Math.min(at ?? last, last)}
              aria-label="Rate by day"
              aria-valuetext={`${weekdayText(point.date, today)}, ${valueText(point.rate, detail)}`}
              onChange={(event) => setAt(Number(event.target.value))}
              onBlur={() => setAt(null)}
            />
          </>
        ) : null}
      </div>
      <ol className="rate-axis" aria-hidden="true">
        {(graph?.ticks ?? ["", "", ""]).map((tick, i) => (
          <li key={i}>{tick}</li>
        ))}
      </ol>
      <p className="rate-dates" aria-hidden="true">
        {graph ? (
          <>
            <span>
              {dayText(graph.points[0].date, today)}
              {detail && stoppedOn(detail) ? ` to ${dayText(stoppedOn(detail), today)}` : ""}
            </span>
            <span>Today</span>
          </>
        ) : null}
      </p>
      {from === null ? (
        <p className="rate-none" role="status">
          {detail === null ? "The graph didn't load." : "The year didn't load. Press 1 year to try again."}
        </p>
      ) : null}
    </div>
  );
}

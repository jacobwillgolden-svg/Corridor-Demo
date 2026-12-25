import { useEffect, useMemo, useRef, useState, type CSSProperties, type PointerEvent } from "react";
import {
  dayText,
  graphOf,
  graphWords,
  MONTH,
  nearest,
  parseRateDetail,
  POLL_MS,
  rangesOf,
  valueText,
  weekdayText,
  type RateDetail,
} from "../rates";

const RETRY_MS = 5_000; // Sooner than the next regular time, while there is nothing to see.
const HOLD_MS = 90; // A finger that rests this long sees the day under it.
const SIDEWAYS_PX = 2; // From here on it's the graph's, no longer the page's. Safari takes a later no only until it scrolls.
const TICK_MS = 8; // On Android. Safari gives a page no way to do it.

async function ask(code: string, days: number, signal: AbortSignal): Promise<RateDetail | null> {
  try {
    const answer = await fetch(`/api/rates/${encodeURIComponent(code)}${days > MONTH ? "?days=365" : ""}`, { cache: "no-store", signal });
    const found = answer.ok ? parseRateDetail(await answer.json()) : null;
    return found?.code === code ? found : null;
  } catch {
    return null; // The price on the card is locked, and stands without it.
  }
}

/** The rate now and its last month, for as long as the price is open. Undefined until there is an answer, null when none came. */
export function useRates(code: string, open: boolean): RateDetail | null | undefined {
  const [detail, setDetail] = useState<RateDetail | null>();
  useEffect(() => {
    if (!open || !code || code === "USD") return;
    let timer = 0;
    const gone = new AbortController();
    async function load() {
      const next = await ask(code, MONTH, gone.signal);
      if (gone.signal.aborted) return;
      setDetail((before) => next ?? (before?.code === code ? before : null)); // One that is missed leaves what there was.
      timer = window.setTimeout(load, next ? POLL_MS : RETRY_MS);
    }
    void load();
    return () => {
      window.clearTimeout(timer);
      gone.abort();
    };
  }, [code, open]);
  return detail && detail.code !== code ? undefined : detail;
}

/** The rate over the last month, week or year. A finger, the mouse or the arrow keys pick a day; let go, and it's back at today. */
export function RateGraph({ code, detail }: { code: string; detail: RateDetail | null | undefined }) {
  const plot = useRef<HTMLDivElement>(null);
  const finger = useRef<{ x: number; y: number; ours: boolean; timer: number } | null>(null);
  const felt = useRef(""); // The last day, or month of a year, that the finger felt.
  const [days, setDays] = useState<number>(MONTH);
  const [year, setYear] = useState<RateDetail | null>(null);
  const [at, setAt] = useState<number | null>(null); // The day that is picked. None: today.

  // Twelve months of it come only when somebody wants them.
  useEffect(() => {
    if (days <= MONTH || year) return;
    const gone = new AbortController();
    void ask(code, days, gone.signal).then((found) => {
      if (gone.signal.aborted) return;
      if (found && found.history_days > MONTH) setYear(found);
      else setDays(MONTH);
    });
    return () => gone.abort();
  }, [code, days, year]);

  const today = detail?.timestamp.slice(0, 10) ?? "";
  const coming = days > MONTH && !year; // The month stands there until then.
  const graph = useMemo(
    () => (detail ? graphOf((days > MONTH && year ? year : detail).series, detail.mid, today, coming ? MONTH : days) : null),
    [detail, year, days, coming, today],
  );
  const ranges = rangesOf(detail ?? null);
  const last = graph ? graph.points.length - 1 : 0;
  const point = graph?.points[Math.min(at ?? last, last)];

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

  function letGo({ pointerType }: PointerEvent) {
    if (pointerType === "mouse" && finger.current) return; // It has left, and the finger is still there.
    window.clearTimeout(finger.current?.timer);
    finger.current = null;
    felt.current = "";
    setAt(null);
  }

  function down({ pointerType, clientX: x, clientY: y, isPrimary }: PointerEvent) {
    if (pointerType === "mouse" || !isPrimary) return;
    finger.current = { x, y, ours: false, timer: window.setTimeout(() => pick(x, true), HOLD_MS) };
  }

  function move({ pointerType, clientX: x, clientY: y, isPrimary }: PointerEvent) {
    if (pointerType === "mouse") return pick(x, false);
    const touch = finger.current;
    if (!touch || !isPrimary) return;
    if (!touch.ours) {
      const across = Math.abs(x - touch.x);
      if (across < SIDEWAYS_PX || across < Math.abs(y - touch.y)) return; // Up and down are the page's.
      touch.ours = true;
      window.clearTimeout(touch.timer);
    }
    pick(x, true);
  }

  return (
    <div className={`quote-chart${at === null ? "" : " picking"}${coming ? " coming" : ""}`} aria-busy={detail === undefined || coming}>
      <div className="rate-ranges" role="group" aria-label="How far back">
        {ranges.map(({ days: back, name }) => (
          <button key={name} type="button" aria-pressed={days === back} onClick={() => setDays(back)}>
            {name}
          </button>
        ))}
      </div>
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
        <i className="rate-rule" />
        <i className="rate-rule" />
        <i className="rate-rule" />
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
            <span>{dayText(graph.points[0].date, today)}</span>
            <span>Today</span>
          </>
        ) : null}
      </p>
      {detail === null ? <p className="rate-none">The graph didn't come. Your price stays as it is.</p> : null}
    </div>
  );
}

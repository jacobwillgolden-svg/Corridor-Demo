import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { Coin } from "../coins/Coin";
import { coins, isSwap, money, type QuoteView, type ReadyView } from "../decisions";
import {
  chartGeometry,
  EASE_MS,
  formatArrival,
  formatShortDate,
  quoteRateText,
  formatRateNumber,
  interpolate,
  parseRateDetail,
  POLL_MS,
  rateLabel,
  type RateDetail,
} from "../rates";
import { isStill, useCount } from "../ui/motion";

export type QuoteState = "open" | "ready" | "sent" | "expired" | "held";

const WORDS: Record<QuoteState, string> = {
  open: "",
  ready: "Say yes to send",
  sent: "Sent",
  expired: "That price has run out",
  held: "A person has to look at this",
};
const SWAP_WORDS: Partial<Record<QuoteState, string>> = { ready: "Say yes to swap", sent: "Swapped" };

/** What looked wrong, in two words. He says the rest. */
const SLIPS: Record<string, string> = {
  zero: "Check the zeros",
  twice: "Sent once today already",
  name: "Check the name",
  place: "Check the country",
};

/** "Maria Lopez" is "ML"; a name we can't read is a dot. */
function initials(name: string): string {
  const letters = name
    .split(/\s+/)
    .filter(Boolean)
    .map((word) => word[0])
    .filter((letter) => /\p{L}/u.test(letter));
  return (letters.length > 1 ? letters[0] + letters[letters.length - 1] : letters[0] ?? "•").toUpperCase();
}

const firstName = (name: string) => name.split(/\s+/)[0] ?? name;

/** Split "1,600.00 USD" into number and code so the box keeps the currency crisp on the right. */
function splitMoney(text: string): { num: string; code: string } {
  const at = text.lastIndexOf(" ");
  if (at < 0) return { num: text, code: "" };
  return { num: text.slice(0, at), code: text.slice(at + 1) };
}

/** A figure that counts up when it changes. Screen readers get the final one at once. */
function CountedValue({ value, show }: { value: number; show: (value: number) => string }) {
  const shown = useCount(value);
  return (
    <>
      <span aria-hidden="true">{show(shown)}</span>
      <span className="sr-only">{show(value)}</span>
    </>
  );
}

/** Smoothly eases the displayed exchange rate via requestAnimationFrame (ease-out cubic). */
function useEasedRate(target: number): number {
  const [shown, setShown] = useState(target);
  const shownRef = useRef(target);

  useEffect(() => {
    if (target === 0) {
      shownRef.current = 0;
      setShown(0);
      return;
    }
    if (isStill() || shownRef.current <= 0 || shownRef.current === target) {
      shownRef.current = target;
      setShown(target);
      return;
    }
    const start = performance.now();
    const from = shownRef.current;
    let frame = 0;
    const step = (now: number) => {
      const t = Math.min(1, Math.max(0, (now - start) / EASE_MS));
      const next = interpolate(from, target, t);
      shownRef.current = next;
      setShown(next);
      if (t < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [target]);

  return shown;
}

type BoxSide = {
  label: string;
  amountNode: ReactNode;
  codeLabel: string;
  rawText: string;
  who?: string;
  under?: ReactNode;
};

function buildSides(quote: QuoteView, ready: ReadyView | null): [BoxSide, BoxSide] {
  const to = ready?.to ?? "";
  const gets = to ? `${firstName(to)} gets` : "They get";

  if (quote.kind === "send_coin") {
    const sent = coins(quote.coinAmount, quote.coin);
    const parts = splitMoney(sent);
    return [
      { label: "You send", amountNode: parts.num, codeLabel: parts.code, rawText: sent },
      {
        label: gets,
        amountNode: parts.num,
        codeLabel: parts.code,
        rawText: sent,
        who: to,
        under: (
          <>
            Worth {money(quote.amount, "USD")}
            {ready?.addressEnd ? (
              <>
                , {ready.newAddress ? "new made-up" : "saved"} wallet ending <b>{ready.addressEnd}</b>
              </>
            ) : null}
          </>
        ),
      },
    ];
  }

  if (quote.kind) {
    const dollars = money(quote.amount, "USD");
    const paid = money(quote.amount + quote.fee, "USD");
    const received = money(quote.amount - quote.fee, "USD");
    const coinText = coins(quote.coinAmount, quote.coin);
    const coinParts = splitMoney(coinText);
    const fromText = coins(quote.fromAmount, quote.fromCoin);
    const fromParts = splitMoney(fromText);


    if (quote.kind === "buy_coin") {
      return [
        { label: "You pay", amountNode: paid.slice(1), codeLabel: "USD", rawText: dollars },
        { label: "You get", amountNode: coinParts.num, codeLabel: coinParts.code, rawText: coinText },
      ];
    }
    if (quote.kind === "sell_coin") {
      return [
        { label: "You sell", amountNode: coinParts.num, codeLabel: coinParts.code, rawText: coinText },
        { label: "You get", amountNode: received.slice(1), codeLabel: "USD", rawText: received },
      ];
    }
    return [
      { label: "You swap", amountNode: fromParts.num, codeLabel: fromParts.code, rawText: fromText },
      { label: "You get", amountNode: coinParts.num, codeLabel: coinParts.code, rawText: coinText },
    ];
  }

  const sentFull = money(quote.amount, quote.currency);
  const receiveCode = quote.receiveCurrency || quote.currency;
  const arrivesFull = money(quote.receiveAmount, receiveCode);
  return [
    {
      label: `You send ${sentFull} · Total paid`,
      amountNode: (
        <CountedValue
          value={quote.amount + quote.fee}
          show={(v) => v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
        />
      ),
      codeLabel: quote.currency,
      rawText: sentFull,
    },
    {
      label: gets,
      amountNode: (
        <CountedValue
          value={quote.receiveAmount}
          show={(v) => v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
        />
      ),
      codeLabel: receiveCode,
      rawText: arrivesFull,
      who: to,
      under: quote.destination ? `Paid out in ${quote.destination}` : undefined,
    },
  ];
}

function askLine(quote: QuoteView, ready: ReadyView | null, send: BoxSide): string {
  if (isSwap(quote.kind)) return `Say yes to swap ${send.rawText}`;
  const to = ready?.to ? firstName(ready.to) : quote.destination;
  return `Say yes to send ${send.rawText}${to ? ` to ${to}` : ""}`;
}

function feeText(fee: number, currency: string): string {
  const num = fee.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return `${num} ${currency || "USD"}`;
}

type Props = { quote: QuoteView; state: QuoteState; ready: ReadyView | null };

function RateChart({ code, active }: { code: string; active: boolean }) {
  const gradientId = useId();
  const [detail, setDetail] = useState<RateDetail | null>(null);

  useEffect(() => {
    if (!active || !code || code === "USD") return;
    let timer: number | undefined;
    const controller = new AbortController();
    async function load() {
      let next: RateDetail | null = null;
      try {
        const res = await fetch(`/api/rates/${encodeURIComponent(code)}`, {
          cache: "no-store", signal: controller.signal,
        });
        if (res.ok) next = parseRateDetail(await res.json());
      } catch {
        // The locked quote remains usable even when the current rate is unavailable.
      }
      if (controller.signal.aborted) return;
      setDetail(next?.code === code ? next : null);
      timer = window.setTimeout(load, POLL_MS);
    }
    void load();
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [code, active]);

  const easedRate = useEasedRate(detail?.mid ?? 0);
  if (!detail) return null;
  const current = easedRate || detail.mid;
  const label = rateLabel(detail);
  const chart = chartGeometry(detail.series, current, 280, 76, detail.timestamp.slice(0, 10));
  if (!chart) return null;
  return (
    <div className="quote-chart">
      <div className="quote-rate-row quote-current">
        <span>
          {active ? "Current mid" : "Mid at last check"} · {detail.kind === "coin" ? "$" : ""}
          <span aria-hidden="true">{formatRateNumber(current, detail.mid)}</span>
          <span className="sr-only">{formatRateNumber(detail.mid)}</span>
          {detail.kind === "coin" ? ` / ${code}` : ` ${code} / USD`}
        </span>
        {label.badge ? <span className="quote-source-badge quote-badge-last">{label.badge}</span> : null}
      </div>
      <div className="quote-chart-grid">
        <svg
          className="quote-chart-svg"
          viewBox="0 0 280 76"
          preserveAspectRatio="none"
          role="img"
          aria-label={`30-day ${code} rate chart. ${label.text}`}
        >
          <defs>
            <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="var(--live)" stopOpacity="0.22" />
              <stop offset="100%" stopColor="var(--live)" stopOpacity="0" />
            </linearGradient>
          </defs>
          <line x1="0" y1={chart.yTop} x2="276" y2={chart.yTop} className="quote-gridline" />
          <line x1="0" y1={chart.yMid} x2="276" y2={chart.yMid} className="quote-gridline" />
          <line x1="0" y1={chart.yBottom} x2="276" y2={chart.yBottom} className="quote-gridline" />
          <line x1="276" y1={chart.yTop} x2="276" y2={chart.yBottom} className="quote-axis-line" />
          <path d={chart.areaD} fill={`url(#${gradientId})`} />
          <path d={chart.pathD} className="quote-chart-line" />
          <circle cx={chart.lastPoint.x} cy={chart.lastPoint.y} r="7" className="quote-chart-halo" />
          <circle cx={chart.lastPoint.x} cy={chart.lastPoint.y} r="3" className="quote-chart-dot" />
        </svg>
        <div className="quote-chart-axis" aria-hidden="true">
          {chart.ticks.map((tick, idx) => (
            <span key={idx}>{formatRateNumber(tick, detail.mid)}</span>
          ))}
        </div>
        <div className="quote-chart-dates" aria-hidden="true">
          <span>{chart.startLabel}</span>
          <span>{chart.endLabel}</span>
        </div>
      </div>
      <p className="quote-source-note">{label.text}</p>
    </div>
  );
}

export function QuoteCard({ quote: quoted, state, ready }: Props) {
  const quote: QuoteView = ready?.on ? { ...quoted, ...ready.on } : quoted;
  const network = quote.kind === "send_coin";
  const swap = isSwap(quote.kind);
  const rateCode = (quote.kind ? quote.coin : quote.receiveCurrency || quote.currency).toUpperCase();
  const active = state === "open" || state === "ready";
  const { headline: rateHeadline, note: rateNote } = quoteRateText(quote);
  const source = quote.rateSource === "last" ? `LAST ${formatShortDate(quote.rateAsOf)}`
    : quote.rateSource === "simulated" ? "Simulated rate"
    : quote.rateSource === "live" ? (quote.kind ? "Powered by CoinPaprika" : "Frankfurter") : "";
  const [send, get] = buildSides(quote, ready);
  const word = state === "ready" ? askLine(quote, ready, send) : (swap && SWAP_WORDS[state]) || WORDS[state];
  const slips = state === "ready" && ready ? ready.slips.filter((slip) => slip in SLIPS) : [];
  const arrival = formatArrival(quote.etaMinutes, quote.fromBank);

  return (
    <div className={`quote quote-${state}${quote.kind ? " quote-coin" : ""}`}>
      <RateChart key={rateCode} code={rateCode} active={active} />
      {rateHeadline ? (
        <div className="quote-rate-block">
          <div className="quote-rate-row">
            <p className="quote-rate-line">{rateHeadline}</p>
            {active ? <span className="quote-source-badge quote-badge-lock">Locked</span> : null}
          </div>
          <p className="quote-desk">
            {rateNote}
            {source ? ` · ${source}` : ""}
          </p>
        </div>
      ) : null}

      <div className="quote-stack">
        <div className="quote-box">
          <span className="quote-box-label">{send.label}</span>
          <div className="quote-box-row">
            <span className="quote-box-amount">{send.amountNode}</span>
            <span className="quote-box-code">{send.codeLabel}</span>
          </div>
          <Coin what={send.codeLabel} moved={state === "sent"} />
        </div>
        <div className="quote-swap-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24">
            <path d="M12 5v14M7 14l5 5 5-5" />
          </svg>
        </div>
        <div className="quote-box">
          <span className="quote-box-label">
            {get.who ? (
              <span className="quote-who" aria-hidden="true">
                {initials(get.who)}
              </span>
            ) : null}
            {get.label}
          </span>
          <div className="quote-box-row">
            <span className="quote-box-amount">{get.amountNode}</span>
            <span className="quote-box-code">{get.codeLabel}</span>
          </div>
          <Coin what={get.codeLabel} moved={state === "sent"} />
        </div>
      </div>

      {get.under ? <p className="quote-gets">{get.under}</p> : null}

      <div className="quote-meta">
        <div className="quote-meta-cell">
          <span className="quote-meta-label">{!quote.kind || network || quote.kind === "swap_coin" ? "Separate fee" : "Includes fees"}</span>
          <span className="quote-meta-value">
            <CountedValue value={quote.fee} show={(v) => feeText(v, quote.currency)} />
          </span>
        </div>
        <div className="quote-meta-cell">
          <span className="quote-meta-label">Should arrive</span>
          <span className="quote-meta-value">{arrival}</span>
        </div>
      </div>

      {quote.route ? (
        <p className="quote-way">
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M12 3l7 3v5c0 4.6-3 8.4-7 10-4-1.6-7-5.4-7-10V6z" />
            <path d="M8.8 12.2l2.2 2.2 4.4-4.6" />
          </svg>
          <span>
            {network && quote.asked ? (
              <>
                <strong>Goes on:</strong> {quote.route}
                <span className="quote-why">, as you asked</span>
              </>
            ) : network && quote.ways === 1 ? (
              <>
                <strong>Goes on:</strong> {quote.route}
                <span className="quote-why">, the only one that fits</span>
              </>
            ) : (
              <>
                <strong>Picked for you:</strong> {quote.route}
                <span className="quote-why">
                  , most reliable of {quote.ways || 3} {network ? "networks" : "ways"}
                </span>
              </>
            )}
          </span>
        </p>
      ) : null}

      {slips.length ? <p className="quote-slip">{slips.map((slip) => SLIPS[slip]).join(". ")}</p> : null}
      {word ? (
        <p className="quote-word" key={state}>
          {state === "sent" ? (
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="12" cy="12" r="10.5" />
              <path d="M7 12.5l3.4 3.4L17 9" />
            </svg>
          ) : null}
          {word}
        </p>
      ) : null}
    </div>
  );
}

import type { ReactNode } from "react";
import { Coin } from "../coins/Coin";
import { coins, isSwap, money, type QuoteView, type ReadyView } from "../decisions";
import { formatArrival, formatRateLine, rateNote } from "../rates";
import { useCount } from "../ui/motion";
import { RateGraph, useRates } from "./RateGraph";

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

type BoxSide = {
  label: string;
  amountNode: ReactNode;
  codeLabel: string;
  rawText: string;
  beside?: string; // What the fee makes of it, what it is worth, or where it goes.
  who?: string;
  under?: ReactNode;
};

const figure = (value: number, cents = 2) => value.toLocaleString("en-US", { minimumFractionDigits: cents, maximumFractionDigits: cents });

/** As it stands in a sentence: "in the Philippines". */
const spoken = (country: string) => (/^(Philippines|United)\b/.test(country) ? `the ${country}` : country);

function buildSides(quote: QuoteView, ready: ReadyView | null): [BoxSide, BoxSide] {
  const to = ready?.to ?? "";
  const gets = to ? `${firstName(to)} gets` : "They get";
  const withFee = `${figure(quote.amount + quote.fee)} with the fee`;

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
    const received = money(quote.amount - quote.fee, "USD");
    const coinText = coins(quote.coinAmount, quote.coin);
    const coinParts = splitMoney(coinText);
    const fromText = coins(quote.fromAmount, quote.fromCoin);
    const fromParts = splitMoney(fromText);

    if (quote.kind === "buy_coin") {
      return [
        { label: "You pay", amountNode: dollars.slice(1), codeLabel: "USD", rawText: dollars, beside: withFee },
        { label: "You get", amountNode: coinParts.num, codeLabel: coinParts.code, rawText: coinText },
      ];
    }
    if (quote.kind === "sell_coin") {
      return [
        { label: "You sell", amountNode: coinParts.num, codeLabel: coinParts.code, rawText: coinText, beside: `worth ${dollars}` },
        { label: "You get", amountNode: received.slice(1), codeLabel: "USD", rawText: received, beside: "after the fee" },
      ];
    }
    return [
      { label: "You swap", amountNode: fromParts.num, codeLabel: fromParts.code, rawText: fromText, beside: `worth ${dollars}` },
      { label: "You get", amountNode: coinParts.num, codeLabel: coinParts.code, rawText: coinText },
    ];
  }

  const receiveCode = quote.receiveCurrency || quote.currency;
  const cents = quote.receiveAmount >= 100_000 && Number.isInteger(quote.receiveAmount) ? 0 : 2; // "39,018,600", as he says it.
  return [
    {
      label: "You send",
      amountNode: <CountedValue value={quote.amount} show={(value) => figure(value)} />,
      codeLabel: quote.currency,
      rawText: money(quote.amount, quote.currency),
      beside: withFee,
    },
    {
      label: gets,
      amountNode: <CountedValue value={quote.receiveAmount} show={(value) => figure(value, cents)} />,
      codeLabel: receiveCode,
      rawText: money(quote.receiveAmount, receiveCode),
      who: to,
      beside: quote.destination ? `in ${spoken(quote.destination)}` : undefined,
    },
  ];
}

function askLine(quote: QuoteView, ready: ReadyView | null, send: BoxSide): string {
  if (isSwap(quote.kind)) return `Say yes to swap ${send.rawText}`;
  const to = ready?.to ? firstName(ready.to) : spoken(quote.destination);
  return `Say yes to send ${send.rawText}${to ? ` to ${to}` : ""}`;
}

type Props = {
  quote: QuoteView;
  state: QuoteState;
  ready: ReadyView | null;
  /** The caller wants another amount than this one, in dollars. The card doesn't change it: only a new quote does. */
  onAmount: (figure: string) => void;
};

function Box({ side, moved, onChange }: { side: BoxSide; moved: boolean; onChange?: () => void }) {
  return (
    <div className="quote-box">
      <span className="quote-box-label">
        {side.who ? (
          <span className="quote-who" aria-hidden="true">
            {initials(side.who)}
          </span>
        ) : null}
        {side.label}
        {onChange ? (
          <svg className="quote-pen" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M4 20l1-4.5L16.5 4 20 7.5 8.5 19z" />
          </svg>
        ) : null}
        {side.beside ? <span className="quote-box-beside">{side.beside}</span> : null}
      </span>
      <div className="quote-box-row">
        <span className="quote-box-amount">{side.amountNode}</span>
        <span className="quote-box-code">{side.codeLabel}</span>
      </div>
      {onChange ? <button type="button" className="quote-change" aria-label="Change the amount" onClick={onChange} /> : null}
      {/* With a key: in the same <img> the coin of the price before would stand until the new picture is here. */}
      <Coin key={side.codeLabel} what={side.codeLabel} moved={moved} onTap={onChange} />
    </div>
  );
}

export function QuoteCard({ quote: quoted, state, ready, onAmount }: Props) {
  const quote: QuoteView = ready?.on ? { ...quoted, ...ready.on } : quoted;
  const network = quote.kind === "send_coin";
  const code = (quote.kind ? quote.coin : quote.receiveCurrency || quote.currency).toUpperCase();
  const open = state === "open" || state === "ready";
  const detail = useRates(code, open);
  const [one, worth] = formatRateLine(quote.currency, quote.receiveCurrency, quote.rate, quote.kind, quote.coin).split("= ");
  const note = rateNote(quote, detail ?? null);
  const [send, get] = buildSides(quote, ready);
  const word = state === "ready" ? askLine(quote, ready, send) : (isSwap(quote.kind) && SWAP_WORDS[state]) || WORDS[state];
  const slips = state === "ready" && ready ? ready.slips.filter((slip) => slip in SLIPS) : [];
  // Only where the caller names dollars. Once it's sent, or with a person, there's nothing left to change.
  const changes = (!quote.kind || quote.kind === "buy_coin") && (open || state === "expired");

  return (
    <div className={`quote quote-${state}${quote.kind ? " quote-coin" : ""}`}>
      {code && code !== "USD" ? <RateGraph key={code} code={code} detail={detail} /> : null}
      {worth ? (
        <div className="quote-rate">
          <p className={`quote-rate-line${worth.length > 10 ? " quote-rate-long" : ""}`}>
            {one}= <strong>{worth}</strong>
          </p>
          {/* Any earlier it may be looked up again: once he knows who calls, or when the money comes from the bank. */}
          {state === "ready" ? (
            <p className="quote-lock">
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <rect x="4" y="10.5" width="16" height="10.5" rx="2.5" />
                <path d="M8 10.5V7a4 4 0 0 1 8 0v3.5" />
              </svg>
              Locked
            </p>
          ) : null}
        </div>
      ) : null}

      {note ? (
        <p className="quote-note">
          {note.source ? (
            <>
              {note.source.by}
              <a href={note.source.link} target="_blank" rel="noreferrer">
                {note.source.name}
                <span className="sr-only">, in a new tab</span>
              </a>
              {note.asOf ? `, ${note.asOf}` : ""} ·{" "}
            </>
          ) : null}
          {note.words}
        </p>
      ) : null}

      <div className="quote-stack">
        <Box side={send} moved={state === "sent"} onChange={changes ? () => onAmount(figure(quote.amount).replace(/\.00$/, "")) : undefined} />
        <div className="quote-swap-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24">
            <path d="M12 5v14M7 14l5 5 5-5" />
          </svg>
        </div>
        <Box side={get} moved={state === "sent"} />
      </div>

      {get.under ? <p className="quote-gets">{get.under}</p> : null}

      <dl className="quote-facts">
        <div>
          <dt>Fee</dt>
          <dd>
            <CountedValue value={quote.fee} show={(fee) => `${figure(fee)} ${quote.currency || "USD"}`} />
            {network || quote.kind === "swap_coin" ? " extra" : ""}
          </dd>
        </div>
        {open || state === "sent" ? (
          <div>
            <dt>Arrives</dt>
            <dd>{formatArrival(quote.etaMinutes, quote.fromBank)}</dd>
          </div>
        ) : null}
      </dl>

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

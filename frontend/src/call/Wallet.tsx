import { useState } from "react";
import { SmallCoin } from "../coins/Coin";
import { coins, money, type Balances } from "../decisions";
import { useCount } from "../ui/motion";

/** The coins he can hold, in this order. */
const COINS = ["USDT", "USDC", "BTC", "ETH"];

function Held({ what, amount }: { what: string; amount: number }) {
  const shown = useCount(amount);
  const [pictured, setPictured] = useState(false); // Until then the name says what it is, on a phone too.
  const figure = (value: number) => (what === "USD" ? money(value, "USD").replace(/\.00$/, "") : coins(value, what).replace(` ${what}`, ""));
  const places = what.startsWith("USD") ? 100 : 1e6;
  return (
    <span className={pictured ? "held" : "held held-bare"}>
      <SmallCoin what={what} onHere={() => setPictured(true)} />
      <span className="held-figure">
        <span aria-hidden="true">{figure(Math.round(shown * places) / places)}</span>
        <span className="sr-only">{what === "USD" ? money(amount, "USD") : coins(amount, what)}</span>
      </span>
      {what === "USD" ? null : (
        <span className="held-name" aria-hidden="true">
          {what}
        </span>
      )}
    </span>
  );
}

type Props = { balances: Balances; bank: boolean; short: boolean };

/** What the caller has, once he knows who they are, in two pockets that don't pay for each other. It changes when money or
 * coins move. `short`: he just said one of them is, so it stays in sight beside the price. */
export function Wallet({ balances, bank, short }: Props) {
  return (
    <dl className={`wallet${short ? " wallet-short" : ""}`} aria-label="Your account">
      <dt>Dollars</dt>
      <dd>
        <Held what="USD" amount={balances.USD ?? 0} />
        {bank ? <span className="wallet-bank">or your bank, by ACH</span> : null}
      </dd>
      <dt>Crypto</dt>
      <dd>
        {COINS.filter((what) => what in balances).map((what) => (
          <Held key={what} what={what} amount={balances[what]} />
        ))}
      </dd>
    </dl>
  );
}

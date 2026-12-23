export type DecisionKind = "allowed" | "refused" | "needs a person" | "stopped";

export type Decision = {
  asked: string;
  decided: DecisionKind;
  why: string;
  spoken?: string;
  moved?: boolean; // Money or coins went out, or were swapped.
};

const SWAPS = ["buy_coin", "sell_coin", "swap_coin"] as const;
export type Swap = (typeof SWAPS)[number];
export const isSwap = (kind: unknown): kind is Swap => SWAPS.some((swap) => swap === kind);

export type QuoteView = {
  amount: number;
  currency: string;
  fee: number;
  rate: number;
  deskRate: number;
  rateSource: string;
  rateAsOf: string;
  expiresAt: number | null;
  etaMinutes: number;
  destination: string;
  receiveAmount: number;
  receiveCurrency: string;
  kind: "" | "send_coin" | Swap; // Nothing: dollars to another country.
  coin: string;
  coinAmount: number;
  fromCoin: string; // One coin for another: the one that goes out.
  fromAmount: number;
  fromBank: boolean; // Pulled from the bank by ACH, so it takes days.
  route: string; // The way our code picked, out of `ways`. For a coin it's a network: "Arbitrum network".
  network: string; // For a coin, the network it goes on: "Arbitrum".
  asked: boolean; // The caller named that network, so nothing was picked.
  ways: number;
  keeps: number; // How often that way does what it promised, in 100.
};

/** What is known once it has been read back: who it goes to, and what looked like a slip. For a coin, also the
 * network the saved address takes, which can differ from the one quoted, and what that network costs. */
export type ReadyView = { to: string; addressEnd: string; newAddress: boolean; slips: string[]; on?: Partial<QuoteView> };

/** What the account holds, as the server has it: USD, USDT, USDC, BTC and ETH. */
export type Balances = Record<string, number>;

function text(value: unknown): string {
  return String(value ?? "").trim();
}

function number(value: unknown): number | null {
  if (typeof value !== "number" && (typeof value !== "string" || !value.trim())) return null;
  const n = typeof value === "number" ? value : Number(value);
  return Number.isFinite(n) ? n : null;
}

export function quoteFromTool(event: Record<string, unknown>): QuoteView | null {
  if (text(event.name) !== "get_quote") return null;
  const result = (event.result ?? {}) as Record<string, unknown>;
  if (!result.allowed) return null;
  const amount = number(result.amount_usd);
  const fee = number(result.fee_usd);
  const rate = number(result.rate);
  const eta = number(result.eta_minutes);
  const receive = number(result.receive_amount);
  const kind = text(result.kind);
  const coinAmount = number(result.coin_amount);
  if (amount === null || fee === null || rate === null || eta === null || receive === null) return null;
  return {
    amount,
    currency: text(result.send_currency) || "USD",
    fee,
    rate,
    deskRate: number(result.desk_rate) ?? rate,
    rateSource: text(result.rate_source),
    rateAsOf: text(result.rate_as_of),
    expiresAt: number(result.expires_at),
    etaMinutes: eta,
    destination: text(result.destination_name),
    receiveAmount: receive,
    receiveCurrency: text(result.receive_currency),
    kind: kind === "send_coin" || isSwap(kind) ? kind : "",
    coin: text(result.coin),
    coinAmount: coinAmount ?? 0,
    fromCoin: text(result.from_coin),
    fromAmount: number(result.from_amount) ?? 0,
    fromBank: text(result.pay_from) === "bank",
    route: text(result.route),
    network: text(result.network),
    asked: false, // Settled at the read-back.
    ways: number(result.routes) ?? 0,
    keeps: number(result.keeps) ?? 0,
  };
}

export function readyFromTool(event: Record<string, unknown>): ReadyView | null {
  const result = (event.result ?? {}) as Record<string, unknown>;
  if (text(event.name) !== "prepare_transfer" || !result.allowed) return null;
  const slips = Array.isArray(result.slips) ? result.slips.map(text) : [];
  const fee = number(result.fee_usd);
  const eta = number(result.eta_minutes);
  const on: Partial<QuoteView> | undefined = text(result.network)
    ? {
        network: text(result.network),
        route: text(result.route),
        asked: Boolean(result.network_asked),
        ...(fee === null ? {} : { fee }),
        ...(eta === null ? {} : { etaMinutes: eta }),
        ...(number(result.keeps) === null ? {} : { keeps: number(result.keeps) as number }),
        ...(number(result.routes) ? { ways: number(result.routes) as number } : {}),
      }
    : undefined;
  return { to: text(result.to), addressEnd: text(result.address_end), newAddress: Boolean(result.new_address), slips, on };
}

/** What he just offered, and waits for a yes to: the bank, a swap, some coins for dollars, or the send a swap was for. */
export function offerFromTool(event: Record<string, unknown>): boolean {
  return Boolean(((event.result ?? {}) as Record<string, unknown>).offer);
}

/** He doesn't know who is calling: not yet, or not any more, because somebody else has the phone. Then the page shows nothing of an account. */
export const isStranger = (stage: string): boolean => stage === "greeting" || stage === "verification";

export function balancesFromTool(event: Record<string, unknown>): Balances | null {
  const held = ((event.result ?? {}) as Record<string, unknown>).balances;
  if (!held || typeof held !== "object") return null;
  const found = Object.entries(held).filter((entry): entry is [string, number] => number(entry[1]) !== null);
  return Object.fromEntries(found.map(([what, value]) => [what, Number(value)]));
}

const STEPS: Record<string, string> = {
  verify_caller: "Check who is calling",
  get_quote: "Look up a quote",
  prepare_transfer: "Prepare the transfer",
  confirm_transfer: "Send it",
  get_payment_status: "Look up a payment",
  hand_off_to_human: "Hand over to a person",
};

export function decisionFromTool(event: Record<string, unknown>): Decision {
  const name = text(event.name);
  const result = (event.result ?? {}) as Record<string, unknown>;
  const swap = isSwap(result.kind);
  const asked =
    swap && name === "confirm_transfer" ? "Make the swap"
    : swap && name === "prepare_transfer" ? "Prepare the swap"
    : STEPS[name] ?? "Take a step";
  const why = text(event.reason);
  const needsPerson = Boolean(result.needs_person) || name === "hand_off_to_human";
  const allowed = Boolean(result.allowed);
  const decided: DecisionKind = needsPerson ? "needs a person" : allowed ? "allowed" : "refused";
  return { asked, decided, why, moved: name === "confirm_transfer" && allowed };
}

export function decisionFromStop(spoken: string, why: string): Decision {
  return {
    asked: "Say something to the caller",
    decided: "stopped",
    why,
    spoken,
  };
}

/** "0.0025 BTC", without zeros nobody needs. */
export function coins(amount: number, coin: string): string {
  return `${amount.toLocaleString("en-US", { maximumFractionDigits: 6 })} ${coin}`;
}

export function money(amount: number, currency: string): string {
  const figure = amount.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return currency === "USD" ? `$${figure}` : `${figure} ${currency}`;
}

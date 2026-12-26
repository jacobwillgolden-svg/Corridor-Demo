from __future__ import annotations

from typing import Any, Protocol
from uuid import uuid4

from app.clock import Clock, SystemClock
from app.coins import DOLLAR_COINS, SELL, SEND, SWAP, rounded
from app.funding import ACH_MINUTES, BALANCE, BANK
from app.routes import with_the_pick
from app.countries import PAYOUT_NAMES
from app.seed import COINS, SWAP_FEE_BPS, clone_corridors, clone_payments
from app.ticker import Ticker, get_ticker


Prices = dict[str, dict[str, Any]]


def _locked_rate(entry: dict[str, Any], side: str) -> dict[str, Any]:
    # The payout uses the mid. The existing fee is charged separately, exactly once.
    return {"rate": entry["mid"], "desk_rate": entry[side],
            "rate_source": entry["source"], "rate_as_of": entry["as_of"]}


class PaymentsAdapter(Protocol):
    def list_corridors(self) -> list[dict[str, Any]]: ...

    def get_corridor(self, corridor_id: str) -> dict[str, Any] | None: ...

    def find_corridor(self, destination: str) -> dict[str, Any] | None: ...

    def get_payment(self, payment_id: str) -> dict[str, Any] | None: ...

    def create_quote(self, corridor_id: str, amount_usd: float, ttl_seconds: int, pay_from: str = BALANCE) -> dict[str, Any]: ...

    def coin_rates(self, coin: str, from_coin: str = "") -> Prices: ...

    def create_coin_quote(
        self, kind: str, coin: str, amount_usd: float | None, coin_amount: float | None, ttl_seconds: int, from_coin: str = "",
        *, prices: Prices | None = None, from_amount: float | None = None,
    ) -> dict[str, Any]: ...

    def get_quote(self, quote_id: str) -> dict[str, Any] | None: ...

    def send_on(self, quote_id: str, networks: tuple[str, ...], named: str = "") -> dict[str, Any]: ...

    def create_transfer(self, payload: dict[str, Any]) -> dict[str, Any]: ...

    def get_transfer(self, transfer_id: str) -> dict[str, Any] | None: ...


class MemoryPaymentsAdapter:
    """In-memory payments mock with seeded corridors, rates, and fees."""

    def __init__(self, clock: Clock | None = None, ticker: Ticker | None = None) -> None:
        self._clock = clock or SystemClock()
        self._ticker = ticker or get_ticker()
        self._corridors = clone_corridors()
        self._payments = clone_payments()
        self._quotes: dict[str, dict[str, Any]] = {}
        self._transfers: dict[str, dict[str, Any]] = {}

    def list_corridors(self) -> list[dict[str, Any]]:
        return [dict(c) for c in self._corridors.values()]

    def get_corridor(self, corridor_id: str) -> dict[str, Any] | None:
        corridor = self._corridors.get(corridor_id)
        return dict(corridor) if corridor else None

    def find_corridor(self, destination: str) -> dict[str, Any] | None:
        needle = destination.strip().lower()
        needle = PAYOUT_NAMES.get(needle, needle).lower()
        for corridor in self._corridors.values():
            if needle in {
                corridor["destination_name"].lower(),
                corridor["destination_country"].lower(),
                corridor["id"].lower(),
            }:
                return dict(corridor)
        return None

    def get_payment(self, payment_id: str) -> dict[str, Any] | None:
        payment = self._payments.get(payment_id)
        return dict(payment) if payment else None

    def create_quote(self, corridor_id: str, amount_usd: float, ttl_seconds: int, pay_from: str = BALANCE) -> dict[str, Any]:
        corridor = self._corridors[corridor_id]
        entry = self._ticker.quote(corridor["receive_currency"])
        fee = round(amount_usd * corridor["fee_bps"] / 10_000 + corridor["fee_flat_usd"], 2)
        receive_amount = round(amount_usd * entry["mid"], 2)
        now = self._clock.now()
        quote = {
            "quote_id": f"Q-{uuid4().hex[:8].upper()}",
            "corridor_id": corridor_id,
            "destination_name": corridor["destination_name"],
            "amount_usd": round(amount_usd, 2),
            "send_currency": corridor["send_currency"],
            "receive_currency": corridor["receive_currency"],
            **_locked_rate(entry, "desk_buy"),
            "fee_usd": fee,
            "receive_amount": receive_amount,
            "eta_minutes": corridor["eta_minutes"],
            "created_at": now,
            "expires_at": now + ttl_seconds,
        }
        self._quotes[quote["quote_id"]] = with_the_pick(quote)
        quote["pay_from"] = pay_from
        if pay_from == BANK:
            quote["eta_minutes"] = ACH_MINUTES  # The bank is the slow part, whichever way it goes on from there.
        return dict(quote)

    def coin_rates(self, coin: str, from_coin: str = "") -> Prices:
        return self._ticker.quotes(coin, from_coin) if from_coin else self._ticker.quotes(coin)

    def create_coin_quote(
        self, kind: str, coin: str, amount_usd: float | None, coin_amount: float | None, ttl_seconds: int, from_coin: str = "",
        *, prices: Prices | None = None, from_amount: float | None = None,
    ) -> dict[str, Any]:
        """A send to a saved contact, or a swap between dollars and a coin. The fee is in dollars either way."""
        item = COINS[coin]
        prices = prices or self.coin_rates(coin, from_coin)
        price = prices[coin]["mid"]
        side = "mid" if kind == SEND else "desk_buy" if kind == SELL else "desk_sell"
        amount = rounded(coin, coin_amount if coin_amount is not None else float(amount_usd or 0) / price)
        usd = round(float(amount_usd) if coin_amount is None and amount_usd is not None else amount * price, 2)
        fee = 0.0 if kind == SEND else round(usd * SWAP_FEE_BPS / 10_000, 2)
        now = self._clock.now()
        quote = {
            "quote_id": f"Q-{uuid4().hex[:8].upper()}",
            "corridor_id": f"{kind}:{coin}",
            "kind": kind,
            "coin": coin,
            "coin_name": item["spoken"],
            "coin_amount": amount,
            "destination_name": "",
            "amount_usd": usd,
            "send_currency": "USD",
            "receive_currency": "USD",
            **_locked_rate(prices[coin], side),
            # A send's fee, time and network are those of the network picked for it, filled in by with_the_pick.
            "fee_usd": fee,
            "receive_amount": round(usd - fee, 2) if kind == SELL else usd,  # Everywhere else the fee is on top.
            "network": "",
            "eta_minutes": 0,
            "created_at": now,
            "expires_at": now + ttl_seconds,
        }
        if kind == SWAP:
            quote["corridor_id"] = f"{kind}:{from_coin}:{coin}"
            quote["from_coin"] = from_coin
            given = from_amount if from_amount is not None else usd / prices[from_coin]["mid"]
            quote["from_amount"] = rounded(from_coin, given)
            if prices[from_coin]["source"] == "simulated" and from_coin not in DOLLAR_COINS:
                quote["rate_source"] = "simulated"
        self._quotes[quote["quote_id"]] = with_the_pick(quote)
        return dict(quote)

    def get_quote(self, quote_id: str) -> dict[str, Any] | None:
        quote = self._quotes.get(quote_id)
        return dict(quote) if quote else None

    def send_on(self, quote_id: str, networks: tuple[str, ...], named: str = "") -> dict[str, Any]:
        """A coin send, priced again on a network the recipient's address can take: the one asked for, or the best of them."""
        quote = self._quotes[quote_id]
        with_the_pick(quote, networks, named)
        return dict(quote)

    def create_transfer(self, payload: dict[str, Any]) -> dict[str, Any]:
        transfer_id = payload.get("transfer_id") or f"TX-{uuid4().hex[:8].upper()}"
        payment_id = payload.get("payment_id") or f"PAY-{uuid4().hex[:6].upper()}"
        transfer = {
            **payload,
            "transfer_id": transfer_id,
            "payment_id": payment_id,
            "status": "confirmed",
            "created_at": self._clock.now(),
        }
        self._transfers[transfer_id] = transfer
        self._payments[payment_id] = {
            "payment_id": payment_id,
            "customer_id": payload["customer_id"],
            "corridor_id": payload["corridor_id"],
            "amount_usd": payload["amount_usd"],
            "recipient_name": payload["recipient_name"],
            "status": "submitted",
            "eta_minutes": payload.get("eta_minutes", 0),
        }
        return dict(transfer)

    def get_transfer(self, transfer_id: str) -> dict[str, Any] | None:
        transfer = self._transfers.get(transfer_id)
        return dict(transfer) if transfer else None

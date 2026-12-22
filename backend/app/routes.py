"""Which way the money goes. Easy apps cost more, and cheap ones hand you a table to study. Here code compares the ways and picks.

The rule: the one that most often does what it promised. Within a point of each other, the cheaper one, then the faster.
All of them are made up, as everything here is.
"""

from __future__ import annotations

from typing import Any

from app.seed import COINS

A_POINT = 1  # Two that differ by less than this are equally reliable.

# name, how it compares with our own price list (fee, minutes), and how often it keeps its promise, in 100.
WAYS: dict[str, tuple[dict[str, Any], ...]] = {
    "send_dollars": (
        {"name": "budget sender", "fee": 0.5, "extra_usd": 0.0, "time": 4.0, "keeps": 91},
        {"name": "local payout partner", "fee": 1.0, "extra_usd": 0.0, "time": 1.0, "keeps": 99},
        {"name": "bank wire", "fee": 1.0, "extra_usd": 25.0, "time": 120.0, "keeps": 97},
    ),
    "swap": (
        {"name": "order book", "fee": 0.4, "extra_usd": 0.0, "time": 1.0, "keeps": 93},
        {"name": "direct swap", "fee": 1.0, "extra_usd": 0.0, "time": 1.0, "keeps": 99},
        {"name": "swap pool", "fee": 0.8, "extra_usd": 0.0, "time": 1.0, "keeps": 95},
    ),
}


def compare(kind: str, fee_usd: float, minutes: float, coin: str = "") -> list[dict[str, Any]]:
    """The ways to do this one transfer, with what each would cost and how long it would take.

    Coins are sent over a network, so for a coin the ways are its networks, each with its own fee and time.
    """
    if kind == "send_coin":
        return [
            {"name": f"{net['name']} network", "network": net["name"], "fee_usd": net["fee_usd"], "eta_minutes": net["eta_minutes"], "keeps": net["keeps"]}
            for net in COINS[coin]["networks"]
        ]
    return [
        {
            "name": way["name"],
            "fee_usd": round(fee_usd * way["fee"] + way["extra_usd"], 2),
            "eta_minutes": round(minutes * way["time"]),
            "keeps": way["keeps"],
        }
        for way in WAYS["send_dollars" if not kind else "swap"]
    ]


def pick(ways: list[dict[str, Any]]) -> dict[str, Any]:
    best = max(way["keeps"] for way in ways)
    return min((way for way in ways if best - way["keeps"] < A_POINT), key=lambda way: (way["fee_usd"], way["eta_minutes"]))


def with_the_pick(quote: dict[str, Any], networks: tuple[str, ...] = (), named: str = "") -> dict[str, Any]:
    """The quote, on the way that was picked, and what he says when they ask why.

    `networks`: for a coin, only those the recipient's saved address can take. `named`: a network the caller asked for,
    already checked to be one of them.
    """
    kind = str(quote.get("kind") or "")
    if kind == "send_coin":
        ways = compare(kind, 0.0, 0.0, str(quote["coin"]))
        ways = [way for way in ways if way["network"] in networks] if networks else ways
        picked = next((way for way in ways if way["network"] == named), None) or pick(ways)
        quote.update(network=picked["network"])
    else:
        ways = compare(kind, float(quote["fee_usd"]), float(quote["eta_minutes"]))
        picked = pick(ways)
    quote.update(fee_usd=picked["fee_usd"], eta_minutes=picked["eta_minutes"], route=picked["name"], keeps=picked["keeps"], routes=ways)
    quote["why_this_way"] = why(quote, chosen=bool(named))
    return quote


def networks_of(coin: str) -> tuple[str, ...]:
    return tuple(net["name"] for net in COINS[coin]["networks"])


def why(quote: dict[str, Any], chosen: bool = False) -> str:
    cheapest = min(quote["routes"], key=lambda way: way["fee_usd"])
    if chosen:
        return f"It's the {quote['route']}, the one you asked for, and it keeps its promise {quote['keeps']} times in 100."
    if len(quote["routes"]) == 1 and quote.get("kind") == "send_coin":
        only = f"network {quote['coin_name']} goes on here" if len(networks_of(quote["coin"])) == 1 else "one this address takes"
        return f"It's the {quote['route']}, the only {only}, and it keeps its promise {quote['keeps']} times in 100."
    said = f"It's the {quote['route']}, and it keeps its promise {quote['keeps']} times in 100."
    if cheapest["name"] != quote["route"]:
        said += f" The cheapest is the {cheapest['name']} at ${cheapest['fee_usd']:,.2f}, but it manages that only {cheapest['keeps']} times in 100."
    return said

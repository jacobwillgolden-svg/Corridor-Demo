"""Everything a visitor can read passes through here. Text we didn't write never reaches the page."""

from __future__ import annotations

import re
from typing import Any

from app.coins import SWAP
from app.policy import WHO_FIRST
from app.redaction import redact
from app.seed import COINS, DESTINATION_LIST, UNSUPPORTED

_STEPS = {
    "caller verified": "The ID and phone digits match, and the caller said both.",
    "needs review by a person": "A person has to look at this account first.",
    "the caller has not said those digits; ask for them": "The caller hasn't said those digits yet.",
    "identity could not be verified": "The details didn't match.",
    "identity could not be verified; a person must continue": "Three tries didn't match, so a person takes over.",
    "verification locked after three failures; a person must continue": "Three tries didn't match, so a person takes over.",
    "unverified caller": "The caller isn't verified yet.",
    WHO_FIRST: "First he asks who is calling. What they asked for is kept.",
    "quote issued": "It compared three ways and picked the most reliable.",
    "destination is required": "No country was given.",
    "amount must be a finite number with at most 2 decimals": "That isn't an amount we can send.",
    "the caller hasn't said an amount; ask how much": "The caller hasn't said an amount yet.",
    "the caller hasn't said that name; ask what the recipient's name is, and don't suggest one": "The caller hasn't said who it's for.",
    "the caller said coins, not dollars; get a quote for the coin they named": "The caller said coins, not dollars.",
    "the caller asked for dollars, not coins; get a dollar quote for the country they named": "The caller asked for dollars, not coins.",
    "the caller hasn't given that destination; ask which country": "The caller hasn't said which country yet.",
    "the caller changed the request; ask for a new quote": "The request changed, so it needs a new quote.",
    "say whether it is send_coin, buy_coin or sell_coin": "It isn't clear yet whether to send it or swap it.",
    "unsupported coin; use BTC, ETH, USDT or USDC": "We handle bitcoin, ether, USDT and USDC only.",
    "under the smallest coin amount, $10": "Ten dollars' worth is the smallest amount.",
    "we don't send that coin on that network": "We don't send this coin on that network.",
    "the saved address can't take that network": "The saved address can't take that network. Coins sent there would be lost.",
    "not enough in the account": "There isn't enough in the account for that and the fee.",
    "no linked bank": "There's no bank linked to this account.",
    UNSUPPORTED: f"We send to {DESTINATION_LIST}.",
    "payment found": "Found on this caller's account.",
    "payment id is required": "No payment number was given.",
    "payment not found": "There's no payment with that number on this account.",
    "payment does not belong to this caller": "There's no payment with that number on this account.",  # Not that somebody else has one.
    "read-back required before confirm": "Nothing moves until it's read back and the caller says yes.",
    "quote id is required": "There's no quote yet.",
    "quote not found": "There's no quote yet.",
    "expired quote": "That quote ran out, so it needs a new one.",
    "recipient name is required": "Nobody was named to receive it.",
    "that isn't a name; ask what the recipient's name is": "That says who it is, not what they're called.",
    "recipient account is invalid": "The account digits aren't valid.",
    "over limit": "That's over this account's limit.",
    "already confirmed": "It was already sent once. It isn't sent twice.",
    "transfer confirmed": "Read back, heard to the end, then a clear yes.",
    "transfer id is required": "Nothing is waiting to be sent.",
    "no read-back on file": "Nothing has been read back yet.",
    "unknown prepared transfer": "Nothing like that is waiting to be sent.",
    "changed amount after the read-back": "The details changed, so it has to be read back again.",
    "the amount isn't the one on the quote": "That amount isn't the one on the quote.",
    "the caller is still talking": "The caller said more, so nothing was sent.",
    "read-back was not played to the end": "The caller hasn't heard the whole read-back.",
    "something else was said since the read-back; prepare it again": "Something else was said first, so it's read back again.",
    "no explicit yes": "The caller hasn't given a clear yes.",
    "sounds like a scam; prepare it again once they say whose idea it is": "It sounds like a scam, so he asks whose idea it is first.",
    "somebody told the caller to send it": "Somebody else is behind this one, so nothing is sent.",
    "handed off to a person": "A person takes over.",
}
_SLIPS = {
    "twice": "The same amount went to the same person today, so he says so first.",
    "name": "The name is close to a saved one, but not the same, so he says so first.",
    "place": "The saved person with that name lives in another country, so he says so first.",
    "zero": "It's far more than usual for this person, so he asks about the zeros first.",
}
_OFFERS = {
    "bank": "The balance is short, so he offers the bank, which takes days.",
    "swap": "The wallet is short of that coin, so he offers to swap another one first.",
    "buy": "The wallet is short of that coin, so he offers to buy some first.",
}
_ALLOWED = "Our code allowed this step."
_REFUSED = "Our code refused this step."

_STOPS = (
    ("before he knew whose", "He was about to speak of an account before he knew whose it is."),
    ("fee", "The fee he was about to say isn't the fee on this call."),
    ("arrival time", "The time he was about to give isn't the one on the quote."),
    ("receive amount", "The amount he was about to say isn't the one on the quote."),
    ("coin", "The coins he was about to name aren't the ones on this call."),
    ("balance", "The balance he was about to give isn't the one on this account."),
    ("send amount", "The amount he was about to say isn't the one on this call."),
    ("recipient", "The name he was about to say isn't the one on this call."),
    ("country", "The country he was about to say isn't the one on this call."),
    ("rate", "The rate he was about to say isn't the one on the quote."),
    ("status", "He was about to report something that hasn't happened."),
    ("sent before", "He was about to say it was sent before it was."),
    ("promise", "He was about to promise something nobody can promise."),
    ("advice", "He was about to give tax, legal or investment advice."),
    ("a person", "He was about to say he's a person. He's an AI."),
    ("limit", "He was about to get the account's limit wrong."),
    ("workings", "He was about to read out something internal."),
)
_STOPPED = "What he was about to say didn't match this call."

_QUOTE = (
    "amount_usd", "send_currency", "fee_usd", "rate", "eta_minutes",
    "destination_name", "receive_amount", "receive_currency",
    "kind", "coin", "coin_name", "coin_amount", "route", "keeps", "network",
    "from_coin", "from_amount", "pay_from",
    "desk_rate", "rate_source", "rate_as_of", "expires_at",
)  # fmt: skip
_ON_THE_NETWORK = ("network", "network_asked", "fee_usd", "eta_minutes", "route", "keeps")  # Settled at prepare, by the address.


def words(text: str) -> str:
    """A spoken line as a caption: private numbers become dots."""
    return re.sub(r"\[redacted-[a-z]+\]", "••••", redact(text))


def step(name: str, result: dict[str, Any]) -> dict[str, Any]:
    allowed = bool(result.get("allowed"))
    event: dict[str, Any] = {
        "type": "tool",
        "name": name,
        "reason": "A person takes over."
        if name == "hand_off_to_human"
        else _STEPS.get(str(result.get("reason")), _ALLOWED if allowed else _REFUSED),
        "result": {
            "allowed": allowed,
            "needs_person": bool(result.get("needs_person"))
            or name == "hand_off_to_human"
            or "a person" in str(result.get("reason")),
            "idempotent": bool(result.get("idempotent")),
        },
    }
    if name == "get_quote" and allowed:
        event["result"].update({key: result[key] for key in _QUOTE if key in result})
        event["result"]["routes"] = len(result.get("routes") or ())
        if result.get("kind") == "send_coin":
            ways = event["result"]["routes"]
            event["reason"] = (
                f"It compared {ways} networks and picked the most reliable."
                if ways > 1
                else "This coin goes on one network here."
            )
    if name in {"verify_caller", "confirm_transfer"} and allowed and isinstance(result.get("balances"), dict):
        event["result"]["balances"] = {coin: result["balances"].get(coin, 0.0) for coin in ("USD", *COINS)}
        if name == "verify_caller":
            event["result"]["bank"] = bool(result.get("bank_linked"))
    offered = result.get("offer_do")
    if not allowed and isinstance(offered, dict):
        event["result"]["offer"] = "bank" if offered.get("pay_from") else "swap" if offered.get("kind") == SWAP else "buy"
        event["reason"] = _OFFERS[event["result"]["offer"]]
    if allowed and result.get("next"):
        event["result"]["offer"] = "send"  # The one the swap was for.
    if name == "prepare_transfer" and allowed and result.get("slips"):
        event["result"]["slips"] = [which for which in result["slips"] if which in _SLIPS]
        event["reason"] = _SLIPS.get(result["slips"][0], event["reason"])
    if name in {"prepare_transfer", "confirm_transfer"} and allowed:
        # Who it goes to, as he reads it back, so the page can name them too.
        event["result"]["to"] = str(result.get("recipient_name") or "")
    if name in {"prepare_transfer", "confirm_transfer"} and allowed and result.get("kind"):
        event["result"]["kind"] = result["kind"]
        event["result"]["address_end"] = str(result.get("address_end") or "")
        event["result"]["new_address"] = bool(result.get("new_address"))
        event["result"]["place"] = str(result.get("place") or "")
    if name == "prepare_transfer" and allowed and result.get("kind") == "send_coin":
        event["result"].update({key: result[key] for key in _ON_THE_NETWORK if key in result})
        event["result"]["routes"] = int(result.get("ways") or 0)
    return event


def stop(why: str) -> str:
    lower = why.lower()
    return next((line for key, line in _STOPS if key in lower), _STOPPED)

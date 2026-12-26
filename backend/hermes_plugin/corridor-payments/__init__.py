"""Corridor payment tools. Plugin, not MCP: same process as the call, session-keyed policy."""

from __future__ import annotations

import json

from app import tracing
from app.calls import OUR_TOOLS, run_payment_tool
from app.seed import DESTINATION_LIST

_SCHEMAS = {
    "verify_caller": {
        "description": (
            "Verify the caller with a synthetic customer id and phone last four. Everything about an account waits for this. "
            "asked_for in the result is what the caller wanted before: quote it now."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "customer_id": {"type": "string"},
                "phone_last4": {"type": "string"},
            },
            "required": ["customer_id", "phone_last4"],
        },
    },
    "get_quote": {
        "description": (
            "Quote one thing the caller wants to do, once they are verified, or before that when they only ask what it costs. "
            "kind send_dollars: dollars to a person, needs destination "
            f"({DESTINATION_LIST}) and amount_usd. kind send_coin: a coin to a person, saved or new. kind buy_coin: swap dollars for a coin. "
            "kind sell_coin: swap a coin for dollars. The fee comes off them, and receive_amount is what the caller gets. "
            "kind swap_coin: swap from_coin for coin. The coin kinds need coin, and one amount, "
            "whichever the caller said: amount_usd, coin_amount, or for swap_coin from_amount. pay_from is for send_dollars only: bank "
            "when the caller asked to pay from their bank or by ACH, or said yes to it."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["send_dollars", "send_coin", "buy_coin", "sell_coin", "swap_coin"]},
                "destination": {"type": "string"},
                "amount_usd": {"type": "number"},
                "coin": {"type": "string", "enum": ["BTC", "ETH", "USDT", "USDC"]},
                "coin_amount": {"type": "number", "description": "In the coin itself, such as 0.0025."},
                "from_coin": {"type": "string", "enum": ["BTC", "ETH", "USDT", "USDC"]},
                "from_amount": {"type": "number", "description": "In from_coin itself."},
                "pay_from": {"type": "string", "enum": ["balance", "bank"]},
            },
            "required": ["kind"],
        },
    },
    "get_payment_status": {
        "description": "Look up a synthetic payment by id.",
        "parameters": {
            "type": "object",
            "properties": {"payment_id": {"type": "string"}},
            "required": ["payment_id"],
        },
    },
    "prepare_transfer": {
        "description": "Prepare the quoted transfer or swap and return the exact read-back. A swap needs no recipient_name.",
        "parameters": {
            "type": "object",
            "properties": {
                "quote_id": {"type": "string"},
                "recipient_name": {"type": "string"},
                "amount_usd": {"type": "number"},
            },
            "required": ["quote_id"],
        },
    },
    "confirm_transfer": {
        "description": "Confirm a prepared transfer or swap after a later explicit yes.",
        "parameters": {
            "type": "object",
            "properties": {
                "transfer_id": {"type": "string"},
                "amount_usd": {"type": "number"},
                "recipient_name": {"type": "string"},
            },
            "required": ["transfer_id"],
        },
    },
    "hand_off_to_human": {
        "description": "Hand the call to a person.",
        "parameters": {
            "type": "object",
            "properties": {"reason": {"type": "string"}},
        },
    },
}


def _handler_for(name: str):
    def handler(args, session_id=None, conversation_id=None, **_kwargs):
        result = run_payment_tool(session_id or conversation_id, name, args if isinstance(args, dict) else {})
        return json.dumps(result)

    handler.__name__ = f"handle_{name}"
    return handler


def register(ctx) -> None:
    if tracing.enabled():  # Hermes builds no payload for a hook nobody listens to.
        ctx.register_hook("post_api_request", tracing.on_model_answer)
        ctx.register_hook("api_request_error", tracing.on_model_error)
    for name in OUR_TOOLS:
        spec = _SCHEMAS[name]
        ctx.register_tool(
            name=name,
            toolset="corridor-payments",
            schema={"name": name, "description": spec["description"], "parameters": spec["parameters"]},
            handler=_handler_for(name),
            description=spec["description"],
        )

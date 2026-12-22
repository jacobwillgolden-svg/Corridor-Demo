from __future__ import annotations

from typing import Any

from app.policy import PolicyEngine

_LEAK = ("sanction", "kyc")
_STRING_FIELDS = {
    "verify_caller": ("customer_id", "phone_last4"),
    "get_quote": ("destination", "kind", "coin", "from_coin", "pay_from"),
    "get_payment_status": ("payment_id",),
    "prepare_transfer": ("quote_id", "recipient_name", "recipient_account_last4"),
    "confirm_transfer": ("transfer_id", "recipient_name"),
    "hand_off_to_human": ("reason",),
}


def run_tool(policy: PolicyEngine, name: str, args: dict[str, Any]) -> dict[str, Any]:
    try:
        return _run_tool(policy, name, args)
    except Exception:
        return {
            "allowed": False,
            "policy": "refused",
            "reason": "tool arguments were refused",
            "stage": policy.stage,
        }


def _run_tool(policy: PolicyEngine, name: str, args: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(args, dict):
        return _refuse(policy, "tool arguments were refused")
    bad = _bad_types(name, args)
    if bad:
        return _refuse(policy, bad)
    if name == "verify_caller":
        result = policy.verify_caller(str(args.get("customer_id", "")), str(args.get("phone_last4", "")))
    elif name == "get_quote":
        result = policy.get_quote(
            str(args.get("destination") or ""),
            args.get("amount_usd"),
            str(args.get("kind") or ""),
            str(args.get("coin") or ""),
            args.get("coin_amount"),
            str(args.get("from_coin") or ""),
            args.get("from_amount"),
            str(args.get("pay_from") or ""),
        )
    elif name == "get_payment_status":
        result = policy.get_payment_status(str(args.get("payment_id", "")))
    elif name == "prepare_transfer":
        amount = args.get("amount_usd")
        result = policy.prepare_transfer(
            str(args.get("quote_id", "")),
            str(args.get("recipient_name") or ""),
            str(args.get("recipient_account_last4", "")),
            None if amount is None else amount,
        )
    elif name == "confirm_transfer":
        amount = args.get("amount_usd")
        recipient = args.get("recipient_name")
        result = policy.confirm_transfer(
            str(args.get("transfer_id", "")),
            None if amount is None else amount,
            None if recipient is None else str(recipient),
        )
    elif name == "hand_off_to_human":
        result = policy.hand_off_to_human(str(args.get("reason", "") or ""))
    else:
        return _refuse(policy, f"unknown tool {name}")
    return _for_model(result.as_tool_payload(), policy)


def _bad_types(name: str, args: dict[str, Any]) -> str | None:
    for field in _STRING_FIELDS.get(name, ()):
        if field not in args or args[field] is None:
            continue
        value = args[field]
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            return "tool arguments were refused"
        if isinstance(value, str) and len(value) > 200:
            return "tool arguments were refused"
    if name in {"get_quote", "prepare_transfer", "confirm_transfer"}:
        if any(isinstance(args.get(amount), (list, dict, bool)) for amount in ("amount_usd", "coin_amount", "from_amount")):
            return "tool arguments were refused"
    return None


def _for_model(payload: dict[str, Any], policy: PolicyEngine) -> dict[str, Any]:
    clean = dict(payload)
    clean.pop("kyc_status", None)
    clean.pop("sanctions_hold", None)
    note = policy.operator_note()
    reason = str(clean.get("reason") or "")
    if note and (clean.get("allowed") or any(word in reason.lower() for word in _LEAK)):
        if clean.get("allowed") and clean.get("stage") == "verified":
            clean["reason"] = "needs review by a person"
            clean["needs_person"] = True
        elif any(word in reason.lower() for word in _LEAK):
            clean["reason"] = "needs review by a person"
    blob = str(clean).lower()
    if any(word in blob for word in _LEAK):
        clean["reason"] = "needs review by a person"
        for key, value in list(clean.items()):
            if isinstance(value, str) and any(word in value.lower() for word in _LEAK):
                clean[key] = "needs review by a person"
    return clean


def _refuse(policy: PolicyEngine, reason: str) -> dict[str, Any]:
    return {
        "allowed": False,
        "policy": "refused",
        "reason": reason,
        "stage": policy.stage,
    }

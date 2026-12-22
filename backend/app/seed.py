from __future__ import annotations

from copy import deepcopy
from typing import Any

# Fixed demo figures as of 2026-12-21. Rates are local units per USD.
# ISO, country, payout currency, rate, fee in basis points, flat USD fee, minutes.
_PAYOUTS = (
    ("PA", "Panama", "PAB", 1.0, 80, 0.40, 12),
    ("CO", "Colombia", "COP", 4120.0, 75, 0.45, 18),
    ("NG", "Nigeria", "NGN", 1580.0, 90, 0.50, 25),
    ("IN", "India", "INR", 83.4, 65, 0.35, 15),
    ("AR", "Argentina", "ARS", 1450.0, 85, 0.45, 20),
    ("AU", "Australia", "AUD", 1.52, 70, 0.35, 15),
    ("BT", "Bhutan", "BTN", 83.4, 90, 0.50, 25),
    ("BR", "Brazil", "BRL", 5.35, 75, 0.45, 18),
    ("CA", "Canada", "CAD", 1.37, 65, 0.35, 12),
    ("FR", "France", "EUR", 0.86, 70, 0.40, 15),
    ("GE", "Georgia", "GEL", 2.7, 80, 0.45, 20),
    ("DE", "Germany", "EUR", 0.86, 70, 0.40, 15),
    ("ID", "Indonesia", "IDR", 16300.0, 85, 0.45, 22),
    ("IL", "Israel", "ILS", 3.45, 75, 0.40, 18),
    ("JP", "Japan", "JPY", 150.0, 70, 0.40, 15),
    ("PK", "Pakistan", "PKR", 280.0, 85, 0.45, 20),
    ("PH", "Philippines", "PHP", 58.0, 75, 0.40, 18),
    ("PL", "Poland", "PLN", 3.7, 70, 0.40, 15),
    ("RW", "Rwanda", "RWF", 1450.0, 90, 0.50, 25),
    ("SG", "Singapore", "SGD", 1.3, 65, 0.35, 12),
    ("ZA", "South Africa", "ZAR", 17.5, 80, 0.45, 20),
    ("KR", "South Korea", "KRW", 1400.0, 75, 0.40, 18),
    ("CH", "Switzerland", "CHF", 0.8, 70, 0.40, 15),
    ("TR", "Turkey", "TRY", 46.0, 80, 0.45, 20),
    ("UA", "Ukraine", "UAH", 42.0, 85, 0.50, 25),
    ("GB", "United Kingdom", "GBP", 0.75, 65, 0.35, 12),
    ("VN", "Vietnam", "VND", 26000.0, 85, 0.45, 22),
)
CORRIDORS: dict[str, dict[str, Any]] = {
    f"US-{code}": {
        "id": f"US-{code}",
        "source_country": "US",
        "destination_country": code,
        "destination_name": name,
        "send_currency": "USD",
        "receive_currency": currency,
        "rate": rate,
        "fee_bps": bps,
        "fee_flat_usd": flat,
        "eta_minutes": minutes,
    }
    for code, name, currency, rate, bps, flat, minutes in _PAYOUTS
}
DESTINATIONS = tuple(row["destination_name"] for row in CORRIDORS.values())
DESTINATION_LIST = ", ".join(DESTINATIONS[:-1]) + " and " + DESTINATIONS[-1]
UNSUPPORTED = f"unsupported corridor; use {DESTINATION_LIST}"
SPOKEN_CURRENCY = {
    "PAB": "balboas", "COP": "pesos", "NGN": "naira", "INR": "rupees",
    "ARS": "Argentine pesos", "AUD": "Australian dollars", "BTN": "ngultrum",
    "BRL": "reais", "CAD": "Canadian dollars", "EUR": "euros", "GEL": "lari",
    "IDR": "rupiah", "ILS": "shekels", "JPY": "yen", "PKR": "Pakistani rupees",
    "PHP": "Philippine pesos", "PLN": "zloty", "RWF": "Rwandan francs",
    "SGD": "Singapore dollars", "ZAR": "rand", "KRW": "won", "CHF": "Swiss francs",
    "TRY": "lira", "UAH": "hryvnias", "GBP": "pounds", "VND": "dong",
}

# Made-up prices, round so they can be followed by ear. A send pays its network, always in dollars. A swap pays us.
# A coin can travel on more than one network, as in Exodus's "Select network". Sent on a network the address can't take,
# it is gone, so code picks the network and says which. `keeps`: how often it does what it promised, in 100.
COINS: dict[str, dict[str, Any]] = {
    "USDT": {"spoken": "USDT", "price_usd": 1.0, "places": 2, "networks": (
        {"name": "Tron", "fee_usd": 1.0, "eta_minutes": 2, "keeps": 99},
        {"name": "Ethereum", "fee_usd": 3.50, "eta_minutes": 4, "keeps": 99},
    )},
    "USDC": {"spoken": "USDC", "price_usd": 1.0, "places": 2, "networks": (
        {"name": "Solana", "fee_usd": 0.25, "eta_minutes": 2, "keeps": 99},
        {"name": "Ethereum", "fee_usd": 3.50, "eta_minutes": 4, "keeps": 99},
        {"name": "Base", "fee_usd": 0.10, "eta_minutes": 2, "keeps": 97},
    )},
    "BTC": {"spoken": "bitcoin", "price_usd": 100_000.0, "places": 6, "networks": (
        {"name": "Bitcoin", "fee_usd": 2.10, "eta_minutes": 30, "keeps": 99},
    )},
    "ETH": {"spoken": "ether", "price_usd": 2_500.0, "places": 5, "networks": (
        {"name": "Ethereum", "fee_usd": 0.85, "eta_minutes": 4, "keeps": 99},
        {"name": "Arbitrum", "fee_usd": 0.15, "eta_minutes": 2, "keeps": 99},
        {"name": "Base", "fee_usd": 0.10, "eta_minutes": 2, "keeps": 97},
    )},
}
SWAP_FEE_BPS = 50
LEAST_COIN_USD = 10.0

# The address book, with what the caller usually sends each person. Anybody else gets a new, made-up address, and the end of each address is all the page ever shows.
# `networks`: the networks each saved address can take. An exchange's deposit address often takes only one.
CONTACTS: dict[str, list[dict[str, Any]]] = {
    "CUST-1001": [
        {"name": "Maria Gonzalez", "place": "Panama", "usual_usd": 200.0, "coins": {"BTC": "7k2f", "USDT": "Rk8v", "USDC": "Hq9d"},
         "networks": {"BTC": ("Bitcoin",), "USDT": ("Tron",), "USDC": ("Solana",)}},
        {"name": "Priya Shah", "place": "India", "usual_usd": 90.0, "coins": {"ETH": "a41c", "USDT": "Jm6y", "USDC": "Tz3m"},
         "networks": {"ETH": ("Ethereum", "Arbitrum"), "USDT": ("Tron", "Ethereum"), "USDC": ("Solana", "Base")}},
        {"name": "Ada Obi", "place": "Nigeria", "usual_usd": 120.0, "coins": {"BTC": "x8wq", "ETH": "09de", "USDT": "Vn5e"},
         "networks": {"BTC": ("Bitcoin",), "ETH": ("Ethereum",), "USDT": ("Tron",)}},
    ],
    "CUST-1004": [{"name": "Maria Gonzalez", "place": "Panama", "coins": {"USDT": "Rk8v", "USDC": "Hq9d"}, "networks": {"USDT": ("Tron",), "USDC": ("Solana",)}}],
}

CUSTOMERS: dict[str, dict[str, Any]] = {
    "CUST-1001": {
        "customer_id": "CUST-1001",
        "full_name": "Alex Rivera",
        "phone_last4": "4412",
        "kyc_status": "complete",
        "sanctions_hold": False,
        "per_transfer_limit_usd": 5000.0,
        "daily_remaining_usd": 5000.0,
        "balances": {"USD": 3000.0, "USDT": 120.0, "USDC": 1500.0, "BTC": 0.04, "ETH": 1.2},
        "bank": True,  # A linked bank account, for ACH.
    },
    "CUST-1002": {
        "customer_id": "CUST-1002",
        "full_name": "Jordan Hale",
        "phone_last4": "2290",
        "kyc_status": "incomplete",
        "sanctions_hold": False,
        "per_transfer_limit_usd": 5000.0,
        "daily_remaining_usd": 5000.0,
        "balances": {"USD": 600.0},
    },
    "CUST-1003": {
        "customer_id": "CUST-1003",
        "full_name": "Sam Okonkwo",
        "phone_last4": "7731",
        "kyc_status": "complete",
        "sanctions_hold": True,
        "per_transfer_limit_usd": 5000.0,
        "daily_remaining_usd": 5000.0,
        "balances": {"USD": 600.0},
    },
    "CUST-1004": {
        "customer_id": "CUST-1004",
        "full_name": "Riley Chen",
        "phone_last4": "1188",
        "kyc_status": "complete",
        "sanctions_hold": False,
        "per_transfer_limit_usd": 200.0,
        "daily_remaining_usd": 200.0,
        "balances": {"USD": 900.0, "USDT": 50.0, "USDC": 50.0, "BTC": 0.0, "ETH": 0.0},
        "bank": True,
    },
}

PAYMENTS: dict[str, dict[str, Any]] = {
    "PAY-24018": {
        "payment_id": "PAY-24018",
        "customer_id": "CUST-1001",
        "corridor_id": "US-PA",
        "amount_usd": 180.0,
        "recipient_name": "Maria Gonzalez",
        "status": "in_transit",
        "eta_minutes": 8,
    },
    "PAY-24019": {
        "payment_id": "PAY-24019",
        "customer_id": "CUST-1001",
        "corridor_id": "US-IN",
        "amount_usd": 90.0,
        "recipient_name": "Priya Shah",
        "status": "delivered",
        "eta_minutes": 0,
    },
}


# What already went out today: to whom, dollars or which coin, and how much. PAY-24018 is still on its way.
SENT_TODAY: dict[str, list[tuple[str, str, float]]] = {"CUST-1001": [("maria gonzalez", "USD", 180.0)]}


def clone_customers() -> dict[str, dict[str, Any]]:
    return deepcopy(CUSTOMERS)


def clone_payments() -> dict[str, dict[str, Any]]:
    return deepcopy(PAYMENTS)


def clone_corridors() -> dict[str, dict[str, Any]]:
    return deepcopy(CORRIDORS)

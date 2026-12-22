from __future__ import annotations

from typing import Any, Protocol

from app.seed import CONTACTS, SENT_TODAY, clone_customers


class CRMAdapter(Protocol):
    def get_customer(self, customer_id: str) -> dict[str, Any] | None: ...

    def verify_identity(self, customer_id: str, phone_last4: str) -> dict[str, Any] | None: ...

    def debit_daily(self, customer_id: str, amount_usd: float) -> None: ...

    def contacts(self, customer_id: str) -> list[dict[str, Any]]: ...

    def save_address(self, customer_id: str, name: str, coin: str, address_end: str, place: str, network: str) -> None: ...

    def move(self, customer_id: str, changes: dict[str, float]) -> None: ...

    def sent_today(self, customer_id: str) -> list[tuple[str, str, float]]: ...

    def note_sent(self, customer_id: str, name: str, what: str, amount_usd: float) -> None: ...


class MemoryCRMAdapter:
    """In-memory CRM mock. Swap this for a customer's system later."""

    def __init__(self, customers: dict[str, dict[str, Any]] | None = None) -> None:
        self._customers = customers if customers is not None else clone_customers()
        self._new: dict[str, list[dict[str, Any]]] = {}  # People and addresses this visitor's own sends have added.
        self._sent = {who: list(sent) for who, sent in SENT_TODAY.items()}  # So the same one twice can be noticed.

    def get_customer(self, customer_id: str) -> dict[str, Any] | None:
        customer = self._customers.get(customer_id)
        return dict(customer) if customer else None

    def verify_identity(self, customer_id: str, phone_last4: str) -> dict[str, Any] | None:
        customer = self.get_customer(customer_id)
        if not customer:
            return None
        if str(customer["phone_last4"]) != str(phone_last4).strip():
            return None
        return customer

    def debit_daily(self, customer_id: str, amount_usd: float) -> None:
        customer = self._customers.get(customer_id)
        if not customer:
            return
        remaining = float(customer["daily_remaining_usd"]) - float(amount_usd)
        customer["daily_remaining_usd"] = round(remaining, 2)

    def contacts(self, customer_id: str) -> list[dict[str, Any]]:
        """The address book: who has a saved address for which coin, and the networks it takes."""
        found = {person["name"]: {**person, "coins": dict(person["coins"]), "networks": dict(person["networks"])} for person in CONTACTS.get(customer_id, [])}
        for added in self._new.get(customer_id, []):
            person = found.setdefault(added["name"], {**added, "coins": {}, "networks": {}})
            person["coins"].update(added["coins"])
            person["networks"].update(added["networks"])
        return list(found.values())

    def save_address(self, customer_id: str, name: str, coin: str, address_end: str, place: str, network: str) -> None:
        self._new.setdefault(customer_id, []).append({"name": name, "place": place, "coins": {coin: address_end}, "networks": {coin: (network,)}})

    def sent_today(self, customer_id: str) -> list[tuple[str, str, float]]:
        return list(self._sent.get(customer_id, []))

    def note_sent(self, customer_id: str, name: str, what: str, amount_usd: float) -> None:
        self._sent.setdefault(customer_id, []).append((name.lower(), what, round(amount_usd, 2)))

    def move(self, customer_id: str, changes: dict[str, float]) -> None:
        """Dollars and coins out of and into the customer's balances."""
        customer = self._customers.get(customer_id)
        if not customer or customer.get("balances") is None:
            return
        held = customer["balances"]
        customer["balances"] = {**held, **{what: round(held.get(what, 0.0) + change, 8) for what, change in changes.items()}}

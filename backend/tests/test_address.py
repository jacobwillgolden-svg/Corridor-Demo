from types import SimpleNamespace

from app.main import _address


def _connection(header: str = ""):
    return SimpleNamespace(client=SimpleNamespace(host="10.0.0.1"), headers={"x-real-ip": header} if header else {})


def test_the_visitor_address_comes_from_railway_edge_only_on_railway(monkeypatch):
    monkeypatch.delenv("RAILWAY_ENVIRONMENT_ID", raising=False)
    assert _address(_connection("203.0.113.9")) == "10.0.0.1"  # Off Railway, a sent header proves nothing.
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_ID", "any")
    assert _address(_connection("203.0.113.9")) == "203.0.113.9"
    assert _address(_connection()) == "10.0.0.1"

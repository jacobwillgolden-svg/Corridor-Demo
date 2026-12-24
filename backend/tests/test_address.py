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


def test_an_ipv6_network_is_one_visitor(monkeypatch):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_ID", "any")

    def seen(address: str) -> str:
        return _address(_connection(address))

    assert seen("2001:db8:1:2::5") == seen("2001:db8:1:2:9f3a:1:2:3")
    assert seen("2001:db8:1:2::5") != seen("2001:db8:1:3::5")
    assert seen("::ffff:203.0.113.7") == "203.0.113.7"
    assert seen("203.0.113.7") != seen("203.0.113.8")
    assert seen("not an address") == "not an address"

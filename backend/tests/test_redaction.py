from app.redaction import redact


def test_card_account_and_id_are_redacted():
    text = "Card 4111 1111 1111 1111 account 123456789012 id 123-45-6789 last four 4412."
    cleaned = redact(text)
    assert "4111" not in cleaned
    assert "123456789012" not in cleaned
    assert "123-45-6789" not in cleaned
    assert "4412" in cleaned
    assert "[redacted-card]" in cleaned


def test_event_log_keeps_numeric_timestamps(tmp_path):
    from app.db import EventLog

    log = EventLog(tmp_path / "e.db")
    log.start_call("c1", "fake", "fake")
    log.add("c1", "tool", {"expires_at": 1700000090.0, "note": "account 123456789012"})
    stored = log.events("c1")[0]["payload"]
    assert stored["expires_at"] == 1700000090.0
    assert "123456789012" not in stored["note"]
    log.close()

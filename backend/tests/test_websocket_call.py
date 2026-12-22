from fastapi.testclient import TestClient

from app.main import create_app


def _until(socket, pred, seen, limit=200):
    for _ in range(limit):
        message = socket.receive()
        if message.get("type") == "websocket.close":
            raise AssertionError(f"socket closed before condition: {seen}")
        if message.get("bytes") is not None:
            seen.append({"audio": len(message["bytes"])})
            continue
        payload = message.get("json")
        if payload is None and message.get("text"):
            import json

            payload = json.loads(message["text"])
        if payload:
            seen.append(payload)
            if payload.get("type") == "turn":
                socket.send_json({"type": "played"})
            if pred(payload):
                return payload
    raise AssertionError(f"condition not met: {seen}")


def test_scripted_call_verify_quote_readback_yes_confirmed():
    app = create_app()
    client = TestClient(app)
    seen: list = []
    with client.websocket_connect("/ws/call") as socket:
        socket.send_json({"type": "start"})
        ready = _until(socket, lambda item: item.get("type") == "ready", seen)
        assert ready["mode"] == "demo"
        assert ready["live"] is False
        socket.send_json({"type": "text", "text": "My customer id is CUST-1001 and the last four is 4412."})
        verify = _until(socket, lambda item: item.get("type") == "tool" and item.get("name") == "verify_caller", seen)
        assert verify["result"]["allowed"] is True
        socket.send_json({"type": "text", "text": "Quote 250 dollars to Panama for Maria Gonzalez."})
        prepare = _until(socket, lambda item: item.get("type") == "tool" and item.get("name") == "prepare_transfer", seen)
        assert prepare["result"]["allowed"] is True
        assert "readback" not in prepare["result"]
        _until(socket, lambda item: item.get("type") == "agent" and "$250" in str(item.get("text") or ""), seen)
        _until(socket, lambda item: item.get("type") == "turn", seen)
        socket.send_json({"type": "text", "text": "Yes, send it."})
        confirm = _until(socket, lambda item: item.get("type") == "tool" and item.get("name") == "confirm_transfer", seen)
        assert confirm["result"]["allowed"] is True
        socket.send_json({"type": "hangup"})

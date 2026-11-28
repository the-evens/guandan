import pytest
from fastapi.testclient import TestClient
from guandan_server.main import create_app


@pytest.fixture
def client():
    return TestClient(create_app(bot_delay=0, static_dir="/nonexistent"))


def recv_state(ws):
    while True:
        msg = ws.receive_json()
        if msg["type"] in ("state", "error", "choose"):
            return msg


def test_create_room(client):
    r = client.post("/api/rooms")
    assert r.status_code == 200 and len(r.json()["id"]) == 6


def test_errors_are_reported(client):
    with client.websocket_connect("/ws/abc") as ws:
        ws.send_json({"type": "hello", "name": "Ann"})
        assert ws.receive_json()["type"] == "welcome"
        recv_state(ws)
        ws.send_json({"type": "start"})
        assert recv_state(ws)["type"] == "error"
        ws.send_json({"type": "sit", "seat": 9})
        assert recv_state(ws)["type"] == "error"


def test_human_plus_three_bots_play_a_full_hand(client):
    with client.websocket_connect("/ws/room1") as ws:
        ws.send_json({"type": "hello", "name": "Ann"})
        token = ws.receive_json()["token"]
        recv_state(ws)
        ws.send_json({"type": "sit", "seat": 0})
        recv_state(ws)
        for seat in (1, 2, 3):
            ws.send_json({"type": "add_bot", "seat": seat, "bot": "random"})
            recv_state(ws)
        ws.send_json({"type": "start"})

        hands_seen = set()
        for _ in range(5000):
            msg = recv_state(ws)
            assert msg["type"] == "state", msg
            g = msg["game"]
            assert len(g["hand"]) == g["card_counts"][0]
            hands_seen.add(g["hand_number"])
            if g["phase"] == "hand_over":
                if g["hand_number"] >= 2:
                    break
                ws.send_json({"type": "next_hand"})
            elif g["phase"] == "return_tribute" and "0" in g["pending_returns"]:
                ws.send_json({"type": "return", "card": g["returnable"][0]})
            elif g["phase"] == "play" and g["turn"] == 0:
                if msg["hint"] and not g["can_pass"]:
                    ws.send_json({"type": "play", **msg["hint"]})
                elif g["can_pass"]:
                    ws.send_json({"type": "pass"})
                else:
                    ws.send_json({"type": "play", **msg["hint"]})
        else:
            pytest.fail("hand never finished")
        assert hands_seen >= {1, 2}

    # Reconnecting with the same token keeps the seat.
    with client.websocket_connect("/ws/room1") as ws:
        ws.send_json({"type": "hello", "token": token, "name": "Ann"})
        ws.receive_json()
        assert recv_state(ws)["you"]["seat"] == 0


def test_spectator_sees_no_hand(client):
    with client.websocket_connect("/ws/r2") as a:
        a.send_json({"type": "hello", "name": "A"})
        a.receive_json()
        recv_state(a)
        a.send_json({"type": "sit", "seat": 0})
        recv_state(a)
        for seat in (1, 2, 3):
            a.send_json({"type": "add_bot", "seat": seat})
            recv_state(a)
        with client.websocket_connect("/ws/r2") as b:
            b.send_json({"type": "hello", "name": "B"})
            b.receive_json()
            a.send_json({"type": "start"})
            for _ in range(5):
                msg = recv_state(b)
                if msg["game"]:
                    assert msg["game"]["hand"] == [] and msg["you"]["seat"] is None
                    break


def test_every_registered_bot_is_offered_and_plays(client):
    from guandan_bots import BOTS

    kinds = list(BOTS)
    assert {"random", "hint", "greedy", "steven", "david", "danzero"} <= set(kinds)
    for i in range(0, len(kinds), 3):
        group = (kinds[i : i + 3] * 3)[:3]
        with client.websocket_connect(f"/ws/allbots{i}") as ws:
            ws.send_json({"type": "hello", "name": "Ann"})
            ws.receive_json()
            assert set(recv_state(ws)["room"]["bots"]) == set(kinds)
            ws.send_json({"type": "sit", "seat": 0})
            recv_state(ws)
            for seat, kind in enumerate(group, start=1):
                ws.send_json({"type": "add_bot", "seat": seat, "bot": kind})
                reply = recv_state(ws)
                assert reply["type"] == "state", reply
            ws.send_json({"type": "start"})
            for _ in range(20000):
                msg = recv_state(ws)
                assert msg["type"] == "state", msg
                g = msg["game"]
                if g["phase"] == "hand_over":
                    break
                if g["phase"] == "play" and g["turn"] == 0:
                    if g["can_pass"]:
                        ws.send_json({"type": "pass"})
                    else:
                        ws.send_json({"type": "play", **msg["hint"]})
            else:
                pytest.fail(f"no hand finished with {group}")

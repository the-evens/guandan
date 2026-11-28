"""FastAPI app: REST for creating rooms, one WebSocket per client per room.

Client -> server messages (JSON, field ``type``):
  hello {token?, name}      first message; server replies {type: "welcome", token}
  sit {seat} | stand | add_bot {seat, bot} | remove_bot {seat} | start | next_hand
  play {cards: [id], combo?}  combo is required only after a "choose" reply
  pass | return {card} | chat {text}
Server -> client: state (personalised snapshot), choose {cards, options}, error {message}
"""

from __future__ import annotations

import asyncio
import contextlib
import os
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from guandan import AmbiguousPlay, IllegalAction

from .rooms import Room, RoomManager, new_token


def create_app(bot_delay: float | None = None, static_dir: str | None = None) -> FastAPI:
    if bot_delay is None:
        bot_delay = float(os.environ.get("GUANDAN_BOT_DELAY", "0.8"))
    app = FastAPI(title="Guandan")
    manager = RoomManager(bot_delay=bot_delay)
    app.state.rooms = manager

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True, "rooms": len(manager.rooms)}

    @app.post("/api/rooms")
    def create_room() -> dict:
        return {"id": manager.create().id}

    @app.websocket("/ws/{room_id}")
    async def ws(websocket: WebSocket, room_id: str) -> None:
        await websocket.accept()
        room = manager.get(room_id.lower()[:32])
        try:
            hello = await websocket.receive_json()
            token = hello.get("token") or new_token()
            name = str(hello.get("name") or "Player").strip()[:24] or "Player"
            async with room.lock:
                room.names[token] = name
                seat = room.seat_of(token)
                if seat is not None:
                    room.seats[seat].name = name
                room.conns[websocket] = token
            await websocket.send_json({"type": "welcome", "token": token})
            await broadcast(room)
            while True:
                msg = await websocket.receive_json()
                await handle(room, websocket, token, msg)
        except WebSocketDisconnect:
            pass
        finally:
            room.conns.pop(websocket, None)
            with contextlib.suppress(Exception):
                await broadcast(room)

    async def handle(room: Room, websocket: WebSocket, token: str, msg: dict) -> None:
        kind = msg.get("type")
        try:
            async with room.lock:
                if kind == "sit":
                    room.sit(token, msg.get("seat"))
                elif kind == "stand":
                    room.stand(token)
                elif kind == "add_bot":
                    room.add_bot(msg.get("seat"), msg.get("bot") or "random")
                elif kind == "remove_bot":
                    room.remove_bot(msg.get("seat"))
                elif kind == "start":
                    room.start(token)
                elif kind == "next_hand":
                    room.next_hand(token)
                elif kind == "play":
                    room.play(token, msg.get("cards") or [], msg.get("combo"))
                elif kind == "pass":
                    room.pass_turn(token)
                elif kind == "return":
                    room.return_tribute(token, msg.get("card"))
                elif kind == "chat":
                    room.say(token, str(msg.get("text", "")))
                elif kind == "rename":
                    name = str(msg.get("name") or "").strip()[:24]
                    if name:
                        room.names[token] = name
                        seat = room.seat_of(token)
                        if seat is not None:
                            room.seats[seat].name = name
                else:
                    raise IllegalAction(f"unknown message {kind!r}")
        except AmbiguousPlay as e:
            await websocket.send_json(
                {
                    "type": "choose",
                    "cards": msg.get("cards"),
                    "options": [o.to_json(room.game.level) for o in e.options],
                }
            )
            return
        except (IllegalAction, ValueError, TypeError, KeyError) as e:
            await websocket.send_json({"type": "error", "message": str(e) or "illegal action"})
            return
        await broadcast(room)
        kick_bots(room)

    def kick_bots(room: Room) -> None:
        if room.bot_task is None or room.bot_task.done():
            room.bot_task = asyncio.create_task(run_bots(room))

    async def run_bots(room: Room) -> None:
        while True:
            async with room.lock:
                actor = room.pending_bot()
            if actor is None:
                return
            await asyncio.sleep(room.bot_delay * (3 if actor == -1 else 1))
            async with room.lock:
                if room.pending_bot() != actor:
                    continue
                room.bot_step(actor)
            await broadcast(room)

    async def broadcast(room: Room) -> None:
        for sock, token in list(room.conns.items()):
            try:
                await sock.send_json(room.snapshot(token))
            except Exception:
                room.conns.pop(sock, None)

    app.state.kick_bots = kick_bots

    static = Path(static_dir or os.environ.get("GUANDAN_STATIC", "web/dist"))
    if static.is_dir():
        app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

        @app.get("/{path:path}")
        def spa(path: str) -> FileResponse:
            root = static.resolve()
            f = (root / path).resolve()
            if path and f.is_file() and f.is_relative_to(root):
                return FileResponse(f)
            return FileResponse(static / "index.html")

    return app


app = create_app()

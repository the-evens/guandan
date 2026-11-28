"""In-memory rooms. Each room has 4 seats (humans or bots) and at most one Game."""

from __future__ import annotations

import asyncio
import secrets
import time
from dataclasses import dataclass, field

from fastapi import WebSocket
from guandan import AmbiguousPlay, Combo, Game, IllegalAction, Phase
from guandan.movegen import Move
from guandan_bots import BOTS, Agent

try:
    import danzero  # noqa: F401  (registers the "danzero" bot when torch is installed)
except ImportError:
    pass

ROOM_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


def new_room_id() -> str:
    return "".join(secrets.choice(ROOM_ALPHABET) for _ in range(6))


def new_token() -> str:
    return secrets.token_urlsafe(16)


@dataclass
class Seat:
    name: str
    token: str | None = None  # None for bots
    bot_kind: str | None = None
    bot: Agent | None = None

    @property
    def is_bot(self) -> bool:
        return self.bot is not None


@dataclass
class Room:
    id: str
    bot_delay: float = 0.8
    seats: list[Seat | None] = field(default_factory=lambda: [None] * 4)
    game: Game | None = None
    names: dict[str, str] = field(default_factory=dict)  # token -> display name
    conns: dict[WebSocket, str] = field(default_factory=dict)  # socket -> token
    chat: list[dict] = field(default_factory=list)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    bot_task: asyncio.Task | None = None
    created: float = field(default_factory=time.time)

    # ----------------------------------------------------------------- seats
    def seat_of(self, token: str) -> int | None:
        for i, s in enumerate(self.seats):
            if s and s.token == token:
                return i
        return None

    def online_tokens(self) -> set[str]:
        return set(self.conns.values())

    def sit(self, token: str, seat: int) -> None:
        self._check_seat(seat)
        if self.game and self.game.phase != Phase.GAME_OVER:
            raise IllegalAction("game in progress")
        if self.seats[seat] is not None:
            raise IllegalAction("seat taken")
        current = self.seat_of(token)
        if current is not None:
            self.seats[current] = None
        self.seats[seat] = Seat(self.names.get(token, "Player"), token=token)

    def stand(self, token: str) -> None:
        if self.game and self.game.phase != Phase.GAME_OVER:
            raise IllegalAction("game in progress")
        current = self.seat_of(token)
        if current is not None:
            self.seats[current] = None

    def add_bot(self, seat: int, kind: str = "random") -> None:
        self._check_seat(seat)
        if self.game and self.game.phase != Phase.GAME_OVER:
            raise IllegalAction("game in progress")
        if self.seats[seat] is not None:
            raise IllegalAction("seat taken")
        if kind not in BOTS:
            raise IllegalAction(f"unknown bot {kind!r}")
        cls = BOTS[kind]
        self.seats[seat] = Seat(f"{cls.name} bot {seat + 1}", bot_kind=kind, bot=cls())

    def remove_bot(self, seat: int) -> None:
        self._check_seat(seat)
        if self.game and self.game.phase != Phase.GAME_OVER:
            raise IllegalAction("game in progress")
        s = self.seats[seat]
        if s and s.is_bot:
            self.seats[seat] = None

    @staticmethod
    def _check_seat(seat: int) -> None:
        if not isinstance(seat, int) or not 0 <= seat < 4:
            raise IllegalAction("bad seat")

    # ------------------------------------------------------------------ game
    def start(self, token: str) -> None:
        if self.seat_of(token) is None:
            raise IllegalAction("only seated players can start")
        if any(s is None for s in self.seats):
            raise IllegalAction("all four seats must be filled")
        if self.game and self.game.phase != Phase.GAME_OVER:
            raise IllegalAction("game already running")
        self.game = Game(seed=secrets.randbits(32))
        self.game.start_hand()

    def next_hand(self, token: str) -> None:
        if self.seat_of(token) is None:
            raise IllegalAction("only seated players can deal")
        if not self.game or self.game.phase != Phase.HAND_OVER:
            raise IllegalAction("hand not over")
        self.game.start_hand()

    def _seat_for_action(self, token: str) -> int:
        seat = self.seat_of(token)
        if seat is None or not self.game:
            raise IllegalAction("you are not playing")
        return seat

    def play(self, token: str, cards: list[int], combo: dict | None) -> None:
        seat = self._seat_for_action(token)
        choice = Combo.from_json(combo) if combo else None
        self.game_required().play(seat, [int(c) for c in cards], choice)

    def pass_turn(self, token: str) -> None:
        self.game_required().pass_turn(self._seat_for_action(token))

    def return_tribute(self, token: str, card: int) -> None:
        self.game_required().return_tribute(self._seat_for_action(token), int(card))

    def game_required(self) -> Game:
        if not self.game:
            raise IllegalAction("no game")
        return self.game

    def say(self, token: str, text: str) -> None:
        text = text.strip()[:300]
        if text:
            self.chat.append({"name": self.names.get(token, "?"), "text": text, "t": time.time()})
            del self.chat[:-100]

    # ------------------------------------------------------------------ bots
    def pending_bot(self) -> int | None:
        """Seat of a bot that must act now, or -1 to auto-deal for an all-bot table."""
        g = self.game
        if not g:
            return None
        if g.phase == Phase.PLAY:
            s = self.seats[g.turn]
            return g.turn if s and s.is_bot else None
        if g.phase == Phase.RETURN_TRIBUTE:
            for seat in sorted(g.pending_returns):
                s = self.seats[seat]
                if s and s.is_bot:
                    return seat
            return None
        if g.phase == Phase.HAND_OVER and all(s and s.is_bot for s in self.seats):
            return -1
        return None

    def bot_step(self, seat: int) -> None:
        g = self.game
        if seat == -1:
            g.start_hand()
            return
        bot = self.seats[seat].bot
        obs = g.observation(seat)
        if g.phase == Phase.RETURN_TRIBUTE:
            g.return_tribute(seat, bot.tribute_return(obs, g.returnable_cards(seat)))
            return
        move = bot.act(obs, g.legal_moves(seat), g.can_pass(seat))
        if move is None:
            g.pass_turn(seat)
        else:
            g.play_move(seat, move)

    # -------------------------------------------------------------- snapshot
    def snapshot(self, token: str | None) -> dict:
        seat = self.seat_of(token) if token else None
        online = self.online_tokens()
        seats = []
        for s in self.seats:
            if s is None:
                seats.append(None)
            else:
                seats.append(
                    {
                        "name": s.name,
                        "bot": s.bot_kind,
                        "online": s.is_bot or s.token in online,
                    }
                )
        g = self.game
        game = None
        hint = None
        if g:
            game = g.observation(seat)
            if seat is not None and g.phase == Phase.PLAY and g.turn == seat:
                h = suggest(g.legal_moves(seat))
                hint = h.to_json(g.level) if h else None
        return {
            "type": "state",
            "room": {
                "id": self.id,
                "seats": seats,
                "spectators": sorted(
                    self.names.get(t, "?") for t in online if self.seat_of(t) is None
                ),
                "chat": self.chat[-50:],
                "bots": {k: v.name for k, v in BOTS.items()},
            },
            "you": {"seat": seat, "name": self.names.get(token, "") if token else ""},
            "game": game,
            "hint": hint,
        }


def suggest(moves: list[Move]) -> Move | None:
    """A simple hint: the weakest move, preferring non-bombs."""
    if not moves:
        return None
    return min(moves, key=lambda m: (m.combo.is_bomb, m.combo.key, m.combo.size))


class RoomManager:
    def __init__(self, bot_delay: float = 0.8):
        self.rooms: dict[str, Room] = {}
        self.bot_delay = bot_delay

    def create(self) -> Room:
        while True:
            rid = new_room_id()
            if rid not in self.rooms:
                break
        return self.get(rid)

    def get(self, rid: str) -> Room:
        if rid not in self.rooms:
            self.rooms[rid] = Room(rid, bot_delay=self.bot_delay)
        return self.rooms[rid]


__all__ = ["AmbiguousPlay", "IllegalAction", "Room", "RoomManager", "new_token"]

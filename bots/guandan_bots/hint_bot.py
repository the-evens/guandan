from __future__ import annotations

from guandan import Move
from guandan.cards import sort_key

from .base import Agent


def weakest_move(moves: list[Move]) -> Move | None:
    """The weakest legal move, preferring non-bombs. This is also the server's hint."""
    if not moves:
        return None
    return min(moves, key=lambda m: (m.combo.is_bomb, m.combo.key, m.combo.size))


class HintBot(Agent):
    """Always plays the hint: the weakest legal move. Never passes when it can play."""

    name = "Hint"

    def __init__(self, seed: int | None = None):
        pass

    def act(self, obs: dict, legal_moves: list[Move], can_pass: bool) -> Move | None:
        return weakest_move(legal_moves)

    def tribute_return(self, obs: dict, options: list[int]) -> int:
        return min(options, key=lambda c: sort_key(c, obs["level"]))

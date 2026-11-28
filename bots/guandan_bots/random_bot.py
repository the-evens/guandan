from __future__ import annotations

import random

from guandan import Move
from guandan.cards import sort_key

from .base import Agent


class RandomBot(Agent):
    """Uniformly random legal move; passes with the same chance as any move."""

    name = "Random"

    def __init__(self, seed: int | None = None):
        self.rng = random.Random(seed)

    def act(self, obs: dict, legal_moves: list[Move], can_pass: bool) -> Move | None:
        n = len(legal_moves) + (1 if can_pass else 0)
        i = self.rng.randrange(n)
        return legal_moves[i] if i < len(legal_moves) else None

    def tribute_return(self, obs: dict, options: list[int]) -> int:
        return min(options, key=lambda c: sort_key(c, obs["level"]))

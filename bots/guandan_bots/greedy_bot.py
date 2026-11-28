from __future__ import annotations

from guandan import Move, is_wild
from guandan.cards import sort_key

from .base import Agent


class GreedyBot(Agent):
    """A simple rule-based player, used as an evaluation baseline.

    - Leading: shed the lowest combo, preferring ones that use more cards and no wilds.
    - Following: never beat the partner; otherwise play the cheapest non-bomb that
      beats the table, and bomb only when an opponent is close to going out.
    """

    name = "Greedy"

    def __init__(self, seed: int | None = None):
        pass

    @staticmethod
    def _cost(m: Move, level: int) -> tuple[int, int, int, int]:
        wilds = sum(1 for c in m.cards if is_wild(c, level))
        return (int(m.combo.is_bomb), wilds, m.combo.key, -len(m.cards))

    def act(self, obs: dict, legal_moves: list[Move], can_pass: bool) -> Move | None:
        level = obs["level"]
        if not legal_moves:
            return None
        hand_size = len(obs["hand"])
        for m in legal_moves:
            if len(m.cards) == hand_size:
                return m  # go out whenever possible
        moves = sorted(legal_moves, key=lambda m: self._cost(m, level))
        if not can_pass:
            return moves[0]
        last = obs["last_play"]
        seat = obs["seat"]
        if last["seat"] == (seat + 2) % 4:
            return None
        best = moves[0]
        if not best.combo.is_bomb:
            return best
        opponents = [(seat + 1) % 4, (seat + 3) % 4]
        danger = min(obs["card_counts"][s] for s in opponents if s not in obs["finished"])
        return best if danger <= 6 else None

    def tribute_return(self, obs: dict, options: list[int]) -> int:
        return min(options, key=lambda c: sort_key(c, obs["level"]))

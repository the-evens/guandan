"""ComboBot: keeps bombs and pairs whole and avoids leaving lone cards.

Rules:
- Leading: play the combo with the most cards. Bombs only when nothing else is left.
- Following: pass if the partner is winning the trick. Otherwise always play when it
  can, but only bomb when the play to beat is itself a bomb.
- Never split a bomb (4+ of a kind, a straight flush, all four jokers) or a pair.
- Among the allowed moves, prefer the one that leaves the fewest straggler cards
  (ranks held exactly once), then the one that uses the fewest wilds, then the weakest.
"""

from __future__ import annotations

from collections import Counter

from guandan import Move
from guandan.cards import BIG_JOKER, NATURAL_RANKS, SMALL_JOKER, face, is_wild, sort_key
from guandan.combos import ComboType

from .base import Agent


class _HandShape:
    """The groups in a hand that a move must not break."""

    def __init__(self, hand: list[int], level: int):
        self.level = level
        self.natural = [c for c in hand if not is_wild(c, level)]
        self.counts = Counter(face(c).rank for c in self.natural)
        self.bomb_ranks = {r for r, n in self.counts.items() if n >= 4 and r in NATURAL_RANKS}
        self.joker_bomb = self.counts[SMALL_JOKER] == 2 and self.counts[BIG_JOKER] == 2
        self.pair_ranks = {r for r, n in self.counts.items() if n == 2}
        self.flush_slots = self._straight_flush_slots()

    def _straight_flush_slots(self) -> set[tuple[int, int]]:
        """(rank, suit) slots that belong to a natural straight flush in the hand."""
        have = {(face(c).rank, face(c).suit) for c in self.natural if face(c).rank in NATURAL_RANKS}
        slots: set[tuple[int, int]] = set()
        for s in range(4):
            for start in range(1, 11):  # A-low (1) up to 10-J-Q-K-A
                ranks = [14 if r == 1 else r for r in range(start, start + 5)]
                if all((r, s) in have for r in ranks):
                    slots.update((r, s) for r in ranks)
        return slots

    def splits(self, move: Move, protect_pairs: bool = True, protect_bombs: bool = True) -> bool:
        taken = Counter(face(c).rank for c in move.cards if not is_wild(c, self.level))
        t = move.combo.type
        if protect_bombs:
            for r in self.bomb_ranks & taken.keys():
                if t != ComboType.BOMB or taken[r] != self.counts[r]:
                    return True
            if self.joker_bomb and (taken[SMALL_JOKER] or taken[BIG_JOKER]):
                if t != ComboType.JOKER_BOMB:
                    return True
            if t != ComboType.STRAIGHT_FLUSH and self.flush_slots:
                left = Counter((face(c).rank, face(c).suit) for c in self.natural)
                left.subtract(
                    (face(c).rank, face(c).suit) for c in move.cards if not is_wild(c, self.level)
                )
                if any(left[slot] <= 0 for slot in self.flush_slots):
                    return True
        if protect_pairs:
            if any(taken[r] == 1 for r in self.pair_ranks):
                return True
        return False

    def stragglers_after(self, move: Move) -> int:
        left = self.counts.copy()
        left.subtract(face(c).rank for c in move.cards if not is_wild(c, self.level))
        return sum(1 for n in left.values() if n == 1)

    def wilds_used(self, move: Move) -> int:
        return sum(1 for c in move.cards if is_wild(c, self.level))


def _strength(move: Move) -> tuple:
    c = move.combo
    return (1, *c.bomb_power()) if c.is_bomb else (0, c.key, 0)


class ComboBot(Agent):
    name = "Combo"

    def __init__(self, seed: int | None = None):
        pass

    def act(self, obs: dict, legal_moves: list[Move], can_pass: bool) -> Move | None:
        shape = _HandShape(obs["hand"], obs["level"])
        last = obs["last_play"]
        if last is None:
            return self._lead(shape, legal_moves)

        partner = (obs["seat"] + 2) % 4
        if last["seat"] == partner:
            return None
        to_beat_is_bomb = last["combo"]["type"] in ("bomb", "straight_flush", "joker_bomb")
        options = [
            m
            for m in legal_moves
            if (to_beat_is_bomb or not m.combo.is_bomb) and not shape.splits(m)
        ]
        if not options:
            return None
        return min(
            options, key=lambda m: (shape.stragglers_after(m), shape.wilds_used(m), _strength(m))
        )

    def _lead(self, shape: _HandShape, moves: list[Move]) -> Move:
        plain = [m for m in moves if not m.combo.is_bomb]
        # Leading must play, so relax the rules step by step if they rule out every move:
        # first allow splitting a pair, then allow a bomb, and only then split a bomb.
        steps = [
            (plain, {}),
            (plain, {"protect_pairs": False}),
            (moves, {}),
            (moves, {"protect_pairs": False}),
        ]
        options = moves
        for pool, kw in steps:
            allowed = [m for m in pool if not shape.splits(m, **kw)]
            if allowed:
                options = allowed
                break
        return min(
            options,
            key=lambda m: (
                -m.combo.size,
                shape.stragglers_after(m),
                shape.wilds_used(m),
                _strength(m),
            ),
        )

    def tribute_return(self, obs: dict, options: list[int]) -> int:
        return min(options, key=lambda c: sort_key(c, obs["level"]))

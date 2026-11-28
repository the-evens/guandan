"""StevenBot: keeps bombs whole, leads long low combos, bombs only when stuck.

Rules:
- Bombs: 4+ of a kind, natural straight flushes, all four jokers. Wild cards are set
  aside to make bombs where they can: first turning triples into bombs (1 wild each),
  then pairs (2 wilds each); any wild left over joins the biggest bomb. The bot never
  plays part of a bomb or one of its set-aside wilds.
- Leading: play the combo with the most cards, and the lowest one among those.
  Bombs only when nothing else is left.
- Following: pass if the partner is winning the trick. Otherwise play if a non-bomb
  beats the play, preferring the move that leaves the fewest lone cards, then the weakest.
  If nothing but a bomb beats an opponent for two turns in a row, bomb on the second.
"""

from __future__ import annotations

from collections import Counter

from guandan import Move
from guandan.cards import (
    BIG_JOKER,
    NATURAL_RANKS,
    SMALL_JOKER,
    face,
    is_wild,
    rank_value,
    sort_key,
)
from guandan.combos import ComboType

from .base import Agent


class _HandShape:
    """The bombs a hand holds or can make, and how a move affects them."""

    def __init__(self, hand: list[int], level: int):
        self.level = level
        self.natural = [c for c in hand if not is_wild(c, level)]
        self.counts = Counter(face(c).rank for c in self.natural)
        self.joker_bomb = self.counts[SMALL_JOKER] == 2 and self.counts[BIG_JOKER] == 2
        self.flush_slots = self._straight_flush_slots()
        self.reserved, self.free_wilds = self._reserve_wilds(len(hand) - len(self.natural))
        self.bomb_ranks = set(self.reserved)

    def _reserve_wilds(self, wilds: int) -> tuple[dict[int, int], int]:
        """Rank -> wilds set aside for that rank's bomb, plus the number of free wilds."""
        reserved = {r: 0 for r in NATURAL_RANKS if self.counts[r] >= 4}
        by_value = sorted(NATURAL_RANKS, key=lambda r: rank_value(r, self.level))
        for need in (1, 2):  # triples first, then pairs
            for r in by_value:
                if self.counts[r] == 4 - need and wilds >= need:
                    reserved[r] = need
                    wilds -= need
        if wilds and reserved:
            biggest = max(reserved, key=lambda r: (self.counts[r] + reserved[r], r))
            reserved[biggest] += wilds
            wilds = 0
        return reserved, wilds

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

    def wilds_used(self, move: Move) -> int:
        return sum(1 for c in move.cards if is_wild(c, self.level))

    def splits_bomb(self, move: Move) -> bool:
        taken = Counter(face(c).rank for c in move.cards if not is_wild(c, self.level))
        t = move.combo.type
        wilds = self.wilds_used(move)
        own_bomb = None
        if t == ComboType.BOMB:
            own_bomb = next(iter(taken), None)
        allowed_wilds = self.free_wilds + (self.reserved.get(own_bomb, 0) if own_bomb else 0)
        if wilds > allowed_wilds:
            return True
        for r in self.bomb_ranks & taken.keys():
            if r != own_bomb or taken[r] != self.counts[r]:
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
        return False

    def stragglers_after(self, move: Move) -> int:
        left = self.counts.copy()
        left.subtract(face(c).rank for c in move.cards if not is_wild(c, self.level))
        return sum(1 for n in left.values() if n == 1)


def _strength(move: Move) -> tuple:
    c = move.combo
    return (1, *c.bomb_power()) if c.is_bomb else (0, c.key, 0)


class StevenBot(Agent):
    name = "Steven"

    def __init__(self, seed: int | None = None):
        self.stuck_turns = 0  # consecutive turns where only a bomb beats an opponent
        self.hand_number = None

    def act(self, obs: dict, legal_moves: list[Move], can_pass: bool) -> Move | None:
        if obs.get("hand_number") != self.hand_number:
            self.hand_number = obs.get("hand_number")
            self.stuck_turns = 0
        shape = _HandShape(obs["hand"], obs["level"])
        last = obs["last_play"]
        if last is None:
            self.stuck_turns = 0
            return self._lead(shape, legal_moves)
        if last["seat"] == (obs["seat"] + 2) % 4:
            self.stuck_turns = 0
            return None

        allowed = [m for m in legal_moves if not shape.splits_bomb(m)]
        plain = [m for m in allowed if not m.combo.is_bomb]
        if plain:
            self.stuck_turns = 0
            return min(plain, key=lambda m: (shape.stragglers_after(m), _strength(m)))

        self.stuck_turns += 1
        bombs = [m for m in allowed if m.combo.is_bomb]
        if self.stuck_turns >= 2 and bombs:
            self.stuck_turns = 0
            return min(bombs, key=_strength)
        return None

    def _lead(self, shape: _HandShape, moves: list[Move]) -> Move:
        allowed = [m for m in moves if not shape.splits_bomb(m)]
        plain = [m for m in allowed if not m.combo.is_bomb]
        options = plain or allowed or moves
        return min(options, key=lambda m: (-m.combo.size, _strength(m)))

    def tribute_return(self, obs: dict, options: list[int]) -> int:
        return min(options, key=lambda c: sort_key(c, obs["level"]))

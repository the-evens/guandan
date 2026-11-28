"""Combination types, classification of a set of cards, and comparison.

Wild cards (hearts of the level rank) make classification ambiguous: the same
cards can form several combos (e.g. ``5 5 W W 6`` is a full house of 5s or of
6s). ``classify`` therefore returns every valid interpretation.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from enum import StrEnum

from .cards import (
    ACE,
    BIG_JOKER,
    NATURAL_RANKS,
    SMALL_JOKER,
    face,
    is_wild,
    rank_name,
    rank_value,
)


class ComboType(StrEnum):
    SINGLE = "single"
    PAIR = "pair"
    TRIPLE = "triple"
    FULL_HOUSE = "full_house"  # triple + pair
    STRAIGHT = "straight"  # exactly 5 consecutive singles
    TUBE = "tube"  # 3 consecutive pairs
    PLATE = "plate"  # 2 consecutive triples
    BOMB = "bomb"  # 4..10 of a kind
    STRAIGHT_FLUSH = "straight_flush"
    JOKER_BOMB = "joker_bomb"  # all four jokers


BOMB_TYPES = frozenset({ComboType.BOMB, ComboType.STRAIGHT_FLUSH, ComboType.JOKER_BOMB})
SEQUENCE_TYPES = frozenset(
    {ComboType.STRAIGHT, ComboType.TUBE, ComboType.PLATE, ComboType.STRAIGHT_FLUSH}
)

# Number of distinct ranks, copies per rank, and the highest legal start for each sequence.
SEQUENCE_SHAPES = {
    ComboType.STRAIGHT: (5, 1, 10),
    ComboType.TUBE: (3, 2, 12),
    ComboType.PLATE: (2, 3, 13),
}


@dataclass(frozen=True, slots=True)
class Combo:
    type: ComboType
    key: int  # rank value for sets/full houses/bombs; start rank (A low = 1) for sequences
    size: int

    @property
    def is_bomb(self) -> bool:
        return self.type in BOMB_TYPES

    def bomb_power(self) -> tuple[int, int]:
        """4 < 5 < straight flush < 6 < 7 < 8 < 9 < 10 < joker bomb."""
        if self.type == ComboType.JOKER_BOMB:
            return (100, 0)
        if self.type == ComboType.STRAIGHT_FLUSH:
            return (11, self.key)
        return (self.size * 2, self.key)

    def to_json(self, level: int | None = None) -> dict:
        return {
            "type": self.type.value,
            "key": self.key,
            "size": self.size,
            "label": label(self, level),
        }

    @staticmethod
    def from_json(d: dict) -> Combo:
        return Combo(ComboType(d["type"]), int(d["key"]), int(d["size"]))


def seq_rank(start: int, offset: int) -> int:
    """Natural rank at ``offset`` in a sequence starting at ``start`` (start 1 = ace low)."""
    r = start + offset
    return ACE if r == 1 else r


def seq_ranks(start: int, length: int) -> list[int]:
    return [seq_rank(start, i) for i in range(length)]


def beats(a: Combo, b: Combo | None) -> bool:
    """Can ``a`` be played on top of ``b``? ``b is None`` means leading."""
    if b is None:
        return True
    if a.is_bomb:
        return not b.is_bomb or a.bomb_power() > b.bomb_power()
    if b.is_bomb:
        return False
    return a.type == b.type and a.size == b.size and a.key > b.key


def classify(cards: list[int], level: int) -> list[Combo]:
    """All combos the given cards can form. Empty list if none."""
    n = len(cards)
    if n == 0:
        return []
    wilds = 0
    counts: Counter[int] = Counter()
    suits: set[int] = set()
    for c in cards:
        if is_wild(c, level):
            wilds += 1
        else:
            f = face(c)
            counts[f.rank] += 1
            suits.add(f.suit)

    has_joker = counts[SMALL_JOKER] + counts[BIG_JOKER] > 0
    out: list[Combo] = []

    if n == 1:
        r = face(cards[0]).rank
        return [Combo(ComboType.SINGLE, rank_value(r, level), 1)]

    if n == 4 and counts[SMALL_JOKER] == 2 and counts[BIG_JOKER] == 2:
        return [Combo(ComboType.JOKER_BOMB, 0, 4)]

    # n of a kind
    natural_ranks = [r for r in counts if counts[r]]
    if len(natural_ranks) <= 1:
        r = natural_ranks[0] if natural_ranks else level
        if r >= SMALL_JOKER:
            if wilds == 0 and n == 2:
                out.append(Combo(ComboType.PAIR, r, 2))
        elif n <= 10:
            t = {2: ComboType.PAIR, 3: ComboType.TRIPLE}.get(n, ComboType.BOMB)
            out.append(Combo(t, rank_value(r, level), n))

    if n == 5:
        out.extend(_full_houses(counts, wilds, level))
    if not has_joker:
        for t, (length, copies, max_start) in SEQUENCE_SHAPES.items():
            if n != length * copies:
                continue
            for start in range(1, max_start + 1):
                ranks = seq_ranks(start, length)
                if any(counts[r] > copies for r in ranks):
                    continue
                if sum(counts[r] for r in ranks) + wilds != n:
                    continue
                if t == ComboType.STRAIGHT and len(suits) <= 1:
                    out.append(Combo(ComboType.STRAIGHT_FLUSH, start, 5))
                else:
                    out.append(Combo(t, start, n))

    # Deduplicate while keeping a stable order (strongest interpretation last).
    seen: set[Combo] = set()
    result = []
    for c in out:
        if c not in seen:
            seen.add(c)
            result.append(c)
    return result


def _full_houses(counts: Counter[int], wilds: int, level: int) -> list[Combo]:
    out = []
    present = {r for r in counts if counts[r]}
    for t in NATURAL_RANKS:
        if counts[t] > 3:
            continue
        for p in [*NATURAL_RANKS, SMALL_JOKER, BIG_JOKER]:
            if p == t or counts[p] > 2:
                continue
            if not present <= {t, p}:
                continue
            if p >= SMALL_JOKER and counts[p] != 2:
                continue  # jokers cannot be substituted by wilds
            if (3 - counts[t]) + (2 - counts[p]) == wilds:
                out.append(Combo(ComboType.FULL_HOUSE, rank_value(t, level), 5))
                break  # the pair rank never affects the comparison key
    return out


def label(c: Combo, level: int | None = None) -> str:
    if c.type in SEQUENCE_TYPES:
        length = SEQUENCE_SHAPES.get(c.type, (5, 1, 10))[0]
        ranks = seq_ranks(c.key, length)
        span = f"{rank_name(ranks[0])}-{rank_name(ranks[-1])}"
        names = {
            ComboType.STRAIGHT: "Straight",
            ComboType.TUBE: "Tube",
            ComboType.PLATE: "Plate",
            ComboType.STRAIGHT_FLUSH: "Straight flush",
        }
        return f"{names[c.type]} {span}"
    if c.type == ComboType.JOKER_BOMB:
        return "Joker bomb"
    r = _rank_from_value(c.key, level)
    names = {
        ComboType.SINGLE: "Single",
        ComboType.PAIR: "Pair",
        ComboType.TRIPLE: "Triple",
        ComboType.FULL_HOUSE: "Full house",
    }
    if c.type == ComboType.BOMB:
        return f"{c.size}-card bomb of {r}"
    return f"{names[c.type]} of {r}"


def _rank_from_value(v: int, level: int | None) -> str:
    if v == 15:
        return rank_name(level) if level else "level cards"
    return rank_name(v)

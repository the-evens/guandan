"""Legal move generation.

``legal_moves`` returns one canonical card choice per distinct combo
(type, key, size), always using as few wild cards as possible. Humans may
select any cards they like; those are validated with ``combos.classify``
instead, so this list only needs to cover every *combo*, not every card choice.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .cards import (
    BIG_JOKER,
    NATURAL_RANKS,
    SMALL_JOKER,
    face,
    is_wild,
    rank_value,
)
from .combos import SEQUENCE_SHAPES, Combo, ComboType, beats, seq_ranks


@dataclass(frozen=True, slots=True)
class Move:
    combo: Combo
    cards: tuple[int, ...]

    def to_json(self, level: int | None = None) -> dict:
        return {"combo": self.combo.to_json(level), "cards": list(self.cards)}


class _Hand:
    """Hand indexed by rank and suit, with wilds kept apart."""

    def __init__(self, cards: list[int], level: int):
        self.level = level
        self.wilds: list[int] = []
        self.by_rank: dict[int, list[int]] = defaultdict(list)
        self.by_rank_suit: dict[tuple[int, int], list[int]] = defaultdict(list)
        for c in sorted(cards):
            if is_wild(c, level):
                self.wilds.append(c)
            else:
                f = face(c)
                self.by_rank[f.rank].append(c)
                self.by_rank_suit[(f.rank, f.suit)].append(c)

    def count(self, r: int) -> int:
        return len(self.by_rank.get(r, ()))

    def take(self, r: int, k: int) -> list[int]:
        return self.by_rank[r][:k]


def legal_moves(hand: list[int], level: int, to_beat: Combo | None = None) -> list[Move]:
    """All distinct combos playable from ``hand`` that beat ``to_beat`` (None = leading)."""
    return [m for m in all_moves(hand, level) if beats(m.combo, to_beat)]


def all_moves(hand: list[int], level: int) -> list[Move]:
    h = _Hand(hand, level)
    w = len(h.wilds)
    moves: list[Move] = []

    def add(t: ComboType, key: int, cards: list[int]) -> None:
        moves.append(Move(Combo(t, key, len(cards)), tuple(sorted(cards))))

    # Sets: singles, pairs, triples, bombs of 4..10 (naturals first, then wilds).
    for r in NATURAL_RANKS:
        c = h.count(r)
        if c == 0 and r != level:
            continue  # cards made only of wilds count as the level rank
        v = rank_value(r, level)
        for size in range(1, 11):
            need = max(0, size - c)
            if need > w:
                break
            if size == 1 and c == 0:
                continue  # a lone wild is covered below as a single of the level rank
            cards = h.take(r, min(c, size)) + h.wilds[:need]
            t = {1: ComboType.SINGLE, 2: ComboType.PAIR, 3: ComboType.TRIPLE}.get(
                size, ComboType.BOMB
            )
            add(t, v, cards)
    if w and h.count(level) == 0:
        add(ComboType.SINGLE, rank_value(level, level), h.wilds[:1])
    for j in (SMALL_JOKER, BIG_JOKER):
        c = h.count(j)
        if c >= 1:
            add(ComboType.SINGLE, j, h.take(j, 1))
        if c >= 2:
            add(ComboType.PAIR, j, h.take(j, 2))
    if h.count(SMALL_JOKER) == 2 and h.count(BIG_JOKER) == 2:
        add(ComboType.JOKER_BOMB, 0, h.take(SMALL_JOKER, 2) + h.take(BIG_JOKER, 2))

    # Full houses: one per triple rank, choosing the cheapest pair.
    for t in NATURAL_RANKS:
        need_t = max(0, 3 - h.count(t))
        if need_t > w:
            continue
        best: tuple[int, int, int] | None = None  # (wilds needed, pair value, rank)
        for p in [*NATURAL_RANKS, SMALL_JOKER, BIG_JOKER]:
            if p == t:
                continue
            cp = h.count(p)
            if p >= SMALL_JOKER:
                if cp < 2:
                    continue
                need_p = 0
            else:
                need_p = max(0, 2 - cp)
            if need_t + need_p > w:
                continue
            cand = (need_p, rank_value(p, level), p)
            if best is None or cand < best:
                best = cand
        if best is not None:
            need_p, _, p = best
            cards = h.take(t, 3 - need_t) + h.take(p, 2 - need_p) + h.wilds[: need_t + need_p]
            add(ComboType.FULL_HOUSE, rank_value(t, level), cards)

    # Sequences.
    for t, (length, copies, max_start) in SEQUENCE_SHAPES.items():
        for start in range(1, max_start + 1):
            ranks = seq_ranks(start, length)
            need = sum(max(0, copies - h.count(r)) for r in ranks)
            if need <= w:
                cards = _pick_sequence(h, ranks, copies, t == ComboType.STRAIGHT)
                if cards is not None:
                    add(t, start, cards)

    # Straight flushes.
    for start in range(1, 11):
        ranks = seq_ranks(start, 5)
        for s in range(4):
            have = [h.by_rank_suit.get((r, s), []) for r in ranks]
            need = sum(1 for x in have if not x)
            if need <= w and need < 5:
                cards = [x[0] for x in have if x] + h.wilds[:need]
                add(ComboType.STRAIGHT_FLUSH, start, cards)

    # Deduplicate by combo (keep the first, i.e. the cheapest card choice).
    seen: set[Combo] = set()
    unique = []
    for m in moves:
        if m.combo not in seen:
            seen.add(m.combo)
            unique.append(m)
    return unique


def _pick_sequence(h: _Hand, ranks: list[int], copies: int, avoid_flush: bool) -> list[int] | None:
    """Choose cards for a sequence. For a plain straight, avoid an accidental flush."""
    picked: list[list[int]] = []
    wild_i = 0
    for r in ranks:
        have = h.take(r, copies)
        missing = copies - len(have)
        picked.append(have + h.wilds[wild_i : wild_i + missing])
        wild_i += missing
    flat = [c for group in picked for c in group]
    if not avoid_flush:
        return flat
    naturals = [c for c in flat if not is_wild(c, h.level)]
    if len({face(c).suit for c in naturals}) > 1:
        return flat
    # All naturals share a suit: swap one position for a card of another suit.
    suit = face(naturals[0]).suit
    for i, r in enumerate(ranks):
        group = picked[i]
        if any(is_wild(c, h.level) for c in group):
            continue
        for c in h.by_rank[r]:
            if face(c).suit != suit:
                flat = [x for j, g in enumerate(picked) for x in (g if j != i else [c])]
                return flat
    return None  # only a straight flush is possible with these ranks and wild usage

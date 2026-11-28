"""DavidBot: plans the hand as the fewest combos and saves bombs for the end.

Rules:
- Plan: split the hand into the fewest combos (ties: fewest singles). Recomputed
  every turn, so it adapts as cards leave the hand.
- Leading: play the plan's biggest combo, lowest first. Switch to leading singles
  once low singles <= control singles + 1, where a control single is a card no
  unseen card beats (unseen = not in this hand and not played this hand).
- Following: pass if the partner is winning. Otherwise play the lowest whole piece
  of the plan that beats the play; failing that, the lowest non-bomb move that
  leaves the plan's bombs intact.
- Bombs: only at the end, when an opponent has <= 6 cards or the plan is down to
  bombs plus at most one other combo.
"""

from __future__ import annotations

from collections import defaultdict
from functools import lru_cache

from guandan import Move
from guandan.cards import (
    BIG_JOKER,
    NATURAL_RANKS,
    NUM_CARDS,
    SMALL_JOKER,
    card_value,
    face,
    is_wild,
    rank_value,
    sort_key,
)
from guandan.combos import SEQUENCE_SHAPES, Combo, ComboType, beats, classify, seq_ranks
from guandan.movegen import all_moves

from .base import Agent

ENDGAME_CARDS = 6
_ORDER = (*NATURAL_RANKS, SMALL_JOKER, BIG_JOKER)
_SET_TYPES = {1: ComboType.SINGLE, 2: ComboType.PAIR, 3: ComboType.TRIPLE}

# A planned piece: (type, anchor, uses, wilds). ``anchor`` is the set/triple rank or the
# sequence start; ``uses`` is a tuple of (rank, count) of natural cards.
Piece = tuple[ComboType, int, tuple[tuple[int, int], ...], int]


def _sub(counts: tuple[int, ...], uses: dict[int, int]) -> tuple[int, ...]:
    c = list(counts)
    for r, n in uses.items():
        c[r] -= n
    return tuple(c)


@lru_cache(maxsize=500_000)
def _plan(counts: tuple[int, ...], wilds: int) -> tuple[tuple[int, int], tuple[Piece, ...]]:
    """Fewest-combo split of a hand given as rank counts (index = rank) plus wilds.

    Returns ((number of combos, number of singles), pieces).
    """
    r = next((x for x in _ORDER if counts[x]), None)
    if r is None:
        if wilds == 0:
            return (0, 0), ()
        # Leftover wilds play as the level rank; anchor 0 marks "wilds only".
        return (1, int(wilds == 1)), ((_SET_TYPES[wilds], 0, (), wilds),)

    best: tuple[tuple[int, int], tuple[Piece, ...]] | None = None

    def consider(piece: Piece, uses: dict[int, int], w_used: int) -> None:
        nonlocal best
        score, rest = _plan(_sub(counts, uses), wilds - w_used)
        cand = ((score[0] + 1, score[1] + (piece[0] == ComboType.SINGLE)), (piece, *rest))
        if best is None or cand[0] < best[0]:
            best = cand

    c = counts[r]
    if r >= SMALL_JOKER:
        if r == SMALL_JOKER and counts[SMALL_JOKER] == 2 and counts[BIG_JOKER] == 2:
            uses = {SMALL_JOKER: 2, BIG_JOKER: 2}
            consider((ComboType.JOKER_BOMB, 0, tuple(uses.items()), 0), uses, 0)
        for k in range(1, c + 1):
            consider((_SET_TYPES[k], r, ((r, k),), 0), {r: k}, 0)
        return best  # type: ignore[return-value]

    # Sets use every natural card of the rank, plus optional wilds.
    for u in range(wilds + 1):
        size = c + u
        if size > 10:
            break
        t = _SET_TYPES.get(size, ComboType.BOMB)
        consider((t, r, ((r, c),), u), {r: c}, u)
        if size == 3:  # full house: this triple plus a pair of another rank
            for p in _ORDER:
                if p == r or not counts[p]:
                    continue
                if p >= SMALL_JOKER:
                    if counts[p] < 2:
                        continue
                    need = 0
                else:
                    need = max(0, 2 - counts[p])
                if u + need <= wilds:
                    take = min(2, counts[p])
                    uses = {r: c, p: take}
                    consider(
                        (ComboType.FULL_HOUSE, r, tuple(uses.items()), u + need), uses, u + need
                    )
        if size == 2:  # full house: this pair plus a triple of another rank
            for t3 in NATURAL_RANKS:
                if t3 == r or not counts[t3]:
                    continue
                need = max(0, 3 - counts[t3])
                if u + need <= wilds:
                    take = min(3, counts[t3])
                    uses = {r: c, t3: take}
                    consider(
                        (ComboType.FULL_HOUSE, t3, tuple(uses.items()), u + need), uses, u + need
                    )

    # Sequences through this rank.
    for t, (length, copies, max_start) in SEQUENCE_SHAPES.items():
        for start in range(1, max_start + 1):
            ranks = seq_ranks(start, length)
            if r not in ranks:
                continue
            need = sum(max(0, copies - counts[x]) for x in ranks)
            if need > wilds:
                continue
            uses = {x: min(copies, counts[x]) for x in ranks if counts[x]}
            consider((t, start, tuple(uses.items()), need), uses, need)
    return best  # type: ignore[return-value]


def _strength(combo: Combo) -> tuple:
    return (1, *combo.bomb_power()) if combo.is_bomb else (0, combo.key, 0)


class _View:
    """This turn's hand, plan, and card counting."""

    def __init__(self, obs: dict):
        self.level = level = obs["level"]
        self.hand: list[int] = list(obs["hand"])
        self.wilds = [c for c in self.hand if is_wild(c, level)]
        self.by_rank: dict[int, list[int]] = defaultdict(list)
        counts = [0] * (BIG_JOKER + 1)
        for c in self.hand:
            if not is_wild(c, level):
                r = face(c).rank
                self.by_rank[r].append(c)
                counts[r] += 1
        _, self.pieces = _plan(tuple(counts), len(self.wilds))
        self._canonical: dict[Combo, Move] | None = None
        self.moves = [m for m in (self._to_move(p) for p in self.pieces) if m is not None]
        self.bombs = [m for m in self.moves if m.combo.is_bomb]
        self.plain = [m for m in self.moves if not m.combo.is_bomb]
        self.bomb_cards = {c for m in self.bombs for c in m.cards}

    def _to_move(self, piece: Piece) -> Move | None:
        t, anchor, uses, w = piece
        taken: dict[int, int] = defaultdict(int)
        cards: list[int] = []
        for r, n in uses:
            cards += self.by_rank[r][taken[r] : taken[r] + n]
            taken[r] += n
        cards += self.wilds[:w]
        if t in (ComboType.STRAIGHT, ComboType.TUBE, ComboType.PLATE):
            key = anchor
        elif t == ComboType.JOKER_BOMB:
            key = 0
        elif anchor == 0:  # wilds only: they play as the level rank
            key = rank_value(self.level, self.level)
        elif anchor >= SMALL_JOKER:
            key = anchor
        else:
            key = rank_value(anchor, self.level)
        combo = Combo(t, key, len(cards))
        if combo in classify(cards, self.level):
            return Move(combo, tuple(sorted(cards)))
        # e.g. a planned straight that happens to be one suit: use the engine's card choice.
        if self._canonical is None:
            self._canonical = {m.combo: m for m in all_moves(self.hand, self.level)}
        return self._canonical.get(combo)

    def control_and_low_singles(self, obs: dict) -> tuple[int, list[Move]]:
        played = {c for p in obs["hand_plays"] for c in p["cards"]}
        unseen = set(range(NUM_CARDS)) - set(self.hand) - played
        top = max((card_value(c, self.level) for c in unseen), default=0)
        free = [c for c in self.hand if c not in self.bomb_cards]
        control = sum(1 for c in free if card_value(c, self.level) >= top)
        low = [m for m in self.plain if m.combo.type == ComboType.SINGLE and m.combo.key < top]
        return control, low

    def keeps_bombs(self, move: Move) -> bool:
        return not (set(move.cards) & self.bomb_cards)


class DavidBot(Agent):
    name = "David"

    def __init__(self, seed: int | None = None):
        pass

    def act(self, obs: dict, legal_moves: list[Move], can_pass: bool) -> Move | None:
        v = _View(obs)
        seat = obs["seat"]
        opp_cards = [obs["card_counts"][s] for s in ((seat + 1) % 4, (seat + 3) % 4)]
        endgame = min((n for n in opp_cards if n), default=0) <= ENDGAME_CARDS or len(v.plain) <= 1

        last = obs["last_play"]
        if last is None:
            return self._lead(obs, v, legal_moves)
        if last["seat"] == (seat + 2) % 4:
            return None

        c = last["combo"]
        to_beat = Combo(ComboType(c["type"]), c["key"], c["size"])
        whole = [m for m in v.plain if beats(m.combo, to_beat)]
        if whole:
            return min(whole, key=lambda m: _strength(m.combo))
        other = [m for m in legal_moves if not m.combo.is_bomb and v.keeps_bombs(m)]
        if other:
            return min(other, key=lambda m: _strength(m.combo))
        if endgame:
            bombs = [m for m in v.bombs if beats(m.combo, to_beat)]
            bombs = bombs or [m for m in legal_moves if m.combo.is_bomb]
            if bombs:
                return min(bombs, key=lambda m: _strength(m.combo))
        return None

    def _lead(self, obs: dict, v: _View, legal_moves: list[Move]) -> Move:
        if not v.plain:
            if v.bombs:
                return min(v.bombs, key=lambda m: _strength(m.combo))
            return min(legal_moves, key=lambda m: (-m.combo.size, _strength(m.combo)))
        control, low = v.control_and_low_singles(obs)
        if low and len(low) <= control + 1:
            return min(low, key=lambda m: m.combo.key)
        combos = [m for m in v.plain if m.combo.type != ComboType.SINGLE] or v.plain
        return min(combos, key=lambda m: (-m.combo.size, _strength(m.combo)))

    def tribute_return(self, obs: dict, options: list[int]) -> int:
        return min(options, key=lambda c: sort_key(c, obs["level"]))

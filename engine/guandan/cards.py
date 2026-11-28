"""Cards, the 108-card double deck, and rank ordering relative to the level.

A card is an int id in 0..107. ``id % 54`` picks the face:
  0..51 -> rank 2 + i // 4, suit i % 4 (S, H, C, D)
  52    -> small joker
  53    -> big joker
The two decks give each face exactly two ids, so cards stay distinguishable.
"""

from __future__ import annotations

from dataclasses import dataclass

SUITS = "SHCD"  # spades, hearts, clubs, diamonds
HEARTS = 1
JOKER_SUIT = 4

# Natural ranks: 2..14 (11=J, 12=Q, 13=K, 14=A). Jokers get ranks above all.
ACE = 14
SMALL_JOKER = 16
BIG_JOKER = 17
NATURAL_RANKS = range(2, 15)

# Ordering values (used to compare singles, pairs, triples, bombs, full houses).
LEVEL_VALUE = 15  # the level rank sits between A and the small joker

RANK_NAMES = {11: "J", 12: "Q", 13: "K", 14: "A", SMALL_JOKER: "SJ", BIG_JOKER: "BJ"}

NUM_CARDS = 108


@dataclass(frozen=True, slots=True)
class Face:
    rank: int
    suit: int

    @property
    def is_joker(self) -> bool:
        return self.rank >= SMALL_JOKER


def face(card: int) -> Face:
    i = card % 54
    if i == 52:
        return Face(SMALL_JOKER, JOKER_SUIT)
    if i == 53:
        return Face(BIG_JOKER, JOKER_SUIT)
    return Face(2 + i // 4, i % 4)


def rank(card: int) -> int:
    return face(card).rank


def suit(card: int) -> int:
    return face(card).suit


def is_joker(card: int) -> bool:
    return card % 54 >= 52


def is_wild(card: int, level: int) -> bool:
    """The two hearts of the level rank are wild."""
    f = face(card)
    return f.rank == level and f.suit == HEARTS


def rank_value(r: int, level: int) -> int:
    """Ordering value of a rank given the current level (not used for sequences)."""
    if r == level:
        return LEVEL_VALUE
    return r


def card_value(card: int, level: int) -> int:
    return rank_value(rank(card), level)


def rank_name(r: int) -> str:
    return RANK_NAMES.get(r, str(r))


def card_name(card: int) -> str:
    f = face(card)
    if f.is_joker:
        return rank_name(f.rank)
    return rank_name(f.rank) + SUITS[f.suit]


def full_deck() -> list[int]:
    return list(range(NUM_CARDS))


def sort_key(card: int, level: int) -> tuple[int, int]:
    return (card_value(card, level), suit(card))

import pytest
from guandan.combos import Combo, beats, classify
from guandan.combos import ComboType as T
from helpers import cards

LEVEL = 2  # wilds are 2H; level cards sit above A


def kinds(spec, level=LEVEL):
    return {(c.type, c.key, c.size) for c in classify(cards(spec), level)}


@pytest.mark.parametrize(
    "spec, expected",
    [
        ("5S", {(T.SINGLE, 5, 1)}),
        ("2S", {(T.SINGLE, 15, 1)}),  # level card ranks above A
        ("5S 5D", {(T.PAIR, 5, 2)}),
        ("5S 6D", set()),
        ("SJ SJ", {(T.PAIR, 16, 2)}),
        ("SJ BJ", set()),
        ("5S 5D 5C", {(T.TRIPLE, 5, 3)}),
        ("5S 5D 5C 5H", {(T.BOMB, 5, 4)}),
        ("5S 5D 5C 9H 9S", {(T.FULL_HOUSE, 5, 5)}),
        ("5S 5D 5C SJ SJ", {(T.FULL_HOUSE, 5, 5)}),
        ("3S 4D 5C 6H 7S", {(T.STRAIGHT, 3, 5)}),
        ("AS 2D 3C 4H 5S", {(T.STRAIGHT, 1, 5)}),  # ace low, level card in natural spot
        ("TS JD QC KH AS", {(T.STRAIGHT, 10, 5)}),
        ("JS QD KC AH 2S", set()),  # no wrap-around
        ("3S 4S 5S 6S 7S", {(T.STRAIGHT_FLUSH, 3, 5)}),
        ("3S 3D 4C 4H 5S 5D", {(T.TUBE, 3, 6)}),
        ("QS QD KC KH AS AD", {(T.TUBE, 12, 6)}),
        ("AS AD 2C 2D 3S 3D", {(T.TUBE, 1, 6)}),
        ("7S 7D 7C 8H 8S 8D", {(T.PLATE, 7, 6)}),
        ("SJ SJ BJ BJ", {(T.JOKER_BOMB, 0, 4)}),
        ("3S 4D 5C 6H 8S", set()),
    ],
)
def test_classify_natural(spec, expected):
    assert kinds(spec) == expected


@pytest.mark.parametrize(
    "spec, expected",
    [
        ("2H", {(T.SINGLE, 15, 1)}),  # a lone wild is just a level card
        ("2H 2H", {(T.PAIR, 15, 2)}),
        ("9S 2H", {(T.PAIR, 9, 2)}),
        ("9S 9D 2H", {(T.TRIPLE, 9, 3)}),
        ("9S 9D 9C 2H 2H", {(T.BOMB, 9, 5), (T.FULL_HOUSE, 9, 5)}),  # WW can be any pair
        ("SJ 2H", set()),  # wilds can't stand in for jokers
        ("3S 4D 2H 6H 7S", {(T.STRAIGHT, 3, 5)}),
        ("3S 4S 2H 6S 7S", {(T.STRAIGHT_FLUSH, 3, 5)}),
        # Ambiguous: full house of 5s (W=5, W=6) or of 6s (W=6, W=6)
        ("5S 5D 2H 2H 6C", {(T.FULL_HOUSE, 5, 5), (T.FULL_HOUSE, 6, 5)}),
        # 3 4 5 6 W: straight 3-7 or 2-6
        ("3S 4D 5C 6S 2H", {(T.STRAIGHT, 3, 5), (T.STRAIGHT, 2, 5)}),
    ],
)
def test_classify_wilds(spec, expected):
    assert kinds(spec) == expected


def test_level_card_in_straight_at_other_level():
    # At level 7, 7S is above A for singles but stays between 6 and 8 in straights.
    assert kinds("5S 6D 7C 8H 9S", level=7) == {(T.STRAIGHT, 5, 5)}
    assert kinds("7S", level=7) == {(T.SINGLE, 15, 1)}
    assert kinds("7H", level=7) == {(T.SINGLE, 15, 1)}


def c(t, key, size):
    return Combo(t, key, size)


def test_beats_same_type():
    assert beats(c(T.PAIR, 9, 2), c(T.PAIR, 8, 2))
    assert not beats(c(T.PAIR, 8, 2), c(T.PAIR, 8, 2))
    assert not beats(c(T.TRIPLE, 9, 3), c(T.PAIR, 8, 2))
    assert beats(c(T.STRAIGHT, 2, 5), c(T.STRAIGHT, 1, 5))
    assert beats(c(T.SINGLE, 15, 1), c(T.SINGLE, 14, 1))  # level card beats A
    assert beats(c(T.SINGLE, 16, 1), c(T.SINGLE, 15, 1))  # small joker beats level card


def test_bomb_order():
    order = [
        c(T.BOMB, 3, 4),
        c(T.BOMB, 15, 4),
        c(T.BOMB, 3, 5),
        c(T.BOMB, 14, 5),
        c(T.STRAIGHT_FLUSH, 1, 5),
        c(T.STRAIGHT_FLUSH, 10, 5),
        c(T.BOMB, 3, 6),
        c(T.BOMB, 3, 7),
        c(T.BOMB, 3, 10),
        c(T.JOKER_BOMB, 0, 4),
    ]
    for i, weaker in enumerate(order):
        for stronger in order[i + 1 :]:
            assert beats(stronger, weaker), (stronger, weaker)
            assert not beats(weaker, stronger), (weaker, stronger)
    assert beats(c(T.BOMB, 3, 4), c(T.PLATE, 13, 6))
    assert not beats(c(T.SINGLE, 17, 1), c(T.BOMB, 3, 4))

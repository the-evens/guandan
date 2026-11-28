import random

from guandan.combos import Combo, beats, classify
from guandan.combos import ComboType as T
from guandan.movegen import all_moves, legal_moves
from helpers import cards


def combos(spec, level=2, to_beat=None):
    return {m.combo for m in legal_moves(cards(spec), level, to_beat)}


def test_basic_sets():
    got = combos("5S 5D 9C")
    assert Combo(T.SINGLE, 5, 1) in got
    assert Combo(T.PAIR, 5, 2) in got
    assert Combo(T.SINGLE, 9, 1) in got
    assert Combo(T.PAIR, 9, 2) not in got


def test_wilds_extend_sets_and_sequences():
    got = combos("9S 9D 9C 2H 3S 4D 6C 7H")
    assert Combo(T.BOMB, 9, 4) in got
    assert Combo(T.STRAIGHT, 3, 5) in got  # 3 4 W 6 7


def test_straight_flush_and_plain_straight_both_found():
    got = combos("3S 4S 5S 6S 7S 7D")
    assert Combo(T.STRAIGHT_FLUSH, 3, 5) in got
    assert Combo(T.STRAIGHT, 3, 5) in got  # using 7D


def test_only_flush_available():
    got = combos("3S 4S 5S 6S 7S")
    assert Combo(T.STRAIGHT_FLUSH, 3, 5) in got
    assert Combo(T.STRAIGHT, 3, 5) not in got


def test_filter_to_beat():
    got = combos("5S 5D 9C 9D SJ", to_beat=Combo(T.PAIR, 6, 2))
    assert got == {Combo(T.PAIR, 9, 2)}


def test_joker_bomb():
    assert Combo(T.JOKER_BOMB, 0, 4) in combos("SJ SJ BJ BJ")


def test_every_generated_move_classifies_consistently():
    """Fuzz: each generated move's cards must classify to that combo."""
    rng = random.Random(0)
    for _ in range(300):
        level = rng.randrange(2, 15)
        hand = rng.sample(range(108), 27)
        for m in all_moves(hand, level):
            assert set(m.cards) <= set(hand)
            assert len(m.cards) == m.combo.size
            assert m.combo in classify(list(m.cards), level), (m, level)


def test_generated_combos_cover_classified_subsets():
    """Fuzz: every combo formed by a random subset of the hand is generated."""
    rng = random.Random(1)
    for _ in range(300):
        level = rng.randrange(2, 15)
        hand = rng.sample(range(108), 27)
        generated = {m.combo for m in all_moves(hand, level)}
        for _ in range(50):
            k = rng.choice([1, 2, 3, 4, 5, 5, 5, 6, 6])
            sub = rng.sample(hand, k)
            for combo in classify(sub, level):
                assert combo in generated, (sub, combo, level)
                assert beats(combo, None)

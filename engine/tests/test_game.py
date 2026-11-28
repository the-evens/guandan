import pytest
from guandan import AmbiguousPlay, Game, IllegalAction, Phase
from guandan.combos import Combo
from guandan.combos import ComboType as T
from helpers import card, cards


def fresh(hands, turn=0, level=2):
    g = Game(seed=0)
    g.levels = [level, level]
    g.hands = [list(h) for h in hands]
    g.phase = Phase.PLAY
    g.turn = turn
    return g


def test_trick_and_lead_return():
    g = fresh([cards("5S 9S"), cards("6S 3D"), cards("7S 3C"), cards("8S 3H")])
    g.play(0, [card("5S")])
    g.play(1, [card("6S")])
    g.pass_turn(2)
    g.pass_turn(3)
    with pytest.raises(IllegalAction):
        g.pass_turn(1)  # it's seat 0's turn
    g.pass_turn(0)
    assert g.turn == 1 and g.last_play is None  # seat 1 won the trick and leads
    with pytest.raises(IllegalAction):
        g.pass_turn(1)  # can't pass when leading


def test_partner_takes_lead_after_going_out():
    g = fresh([cards("AS"), cards("3D 4D"), cards("3C 4C"), cards("3H 4H")])
    g.play(0, [card("AS")])  # seat 0 goes out
    assert g.finished == [0]
    g.pass_turn(1)
    g.pass_turn(2)
    g.pass_turn(3)
    assert g.turn == 2  # partner of seat 0 leads


def test_double_win_scores_three_levels_and_ends_hand():
    g = fresh([cards("AS"), cards("3D 4D"), cards("KC"), cards("3H 4H")])
    g.play(0, [card("AS")])
    g.pass_turn(1)
    g.pass_turn(2)
    g.pass_turn(3)
    g.play(2, [card("KC")])
    assert g.phase == Phase.HAND_OVER
    assert g.results[-1].finish[:2] == [0, 2]
    assert g.levels == [5, 2] and g.level_team == 0


def test_ambiguous_play_requires_choice():
    hand = cards("5S 5D 2H 2H 6C 9S")
    g = fresh([hand, cards("3D"), cards("3C"), cards("3H")])
    sel = cards("5S 5D 2H 2H 6C")
    with pytest.raises(AmbiguousPlay) as e:
        g.play(0, sel)
    assert {o.key for o in e.value.options} == {5, 6}
    g.play(0, sel, Combo(T.FULL_HOUSE, 6, 5))
    assert g.last_play.combo.key == 6


def test_cannot_play_cards_not_held_or_weaker():
    g = fresh([cards("5S 9S"), cards("4S 3D"), cards("7S"), cards("8S")])
    with pytest.raises(IllegalAction):
        g.play(0, [card("7S")])
    g.play(0, [card("5S")])
    with pytest.raises(IllegalAction):
        g.play(1, [card("4S")])


def test_winning_at_ace_requires_partner_not_last():
    g = fresh([cards("AS"), cards("3D 4D"), cards("KC 3S"), cards("3H 4H")], level=14)
    g.level_team = 0
    g.play(0, [card("AS")])
    for s in (1, 2, 3):
        g.pass_turn(s)
    # Seat 2 leads; let seat 1 and 3 empty their hands first so partner is last.
    g.play(2, [card("3S")])
    g.play(3, [card("4H")])
    g.pass_turn(1)
    g.pass_turn(2)
    g.play(3, [card("3H")])  # seat 3 out
    g.play(1, [card("4D")])
    g.pass_turn(2)
    g.play(1, [card("3D")])  # seat 1 out -> team 1 both out, seat 2 last
    assert g.results[-1].finish == [0, 3, 1, 2]
    assert g.phase == Phase.HAND_OVER  # team 0 won the hand but partner was last: no game win
    assert g.results[-1].winning_team == 0 and not g.results[-1].game_won


def test_winning_at_ace():
    g = fresh([cards("AS"), cards("3D 4D"), cards("KC"), cards("3H 4H")], level=14)
    g.level_team = 0
    g.play(0, [card("AS")])
    for s in (1, 2, 3):
        g.pass_turn(s)
    g.play(2, [card("KC")])
    assert g.phase == Phase.GAME_OVER and g.winner == 0


def _after_hand(finish, seed=0):
    g = Game(seed=seed)
    g.start_hand()
    g.phase = Phase.HAND_OVER
    from guandan.game import HandResult

    g.results.append(HandResult(finish, finish[0] % 2, 1, [2, 2], False))
    g.level_team = finish[0] % 2
    return g


def test_single_tribute_and_return():
    for seed in range(30):
        g = _after_hand([0, 1, 2, 3], seed)
        g.start_hand()
        if g.anti_tribute:
            assert g.phase == Phase.PLAY and g.turn == 0
            continue
        assert g.phase == Phase.RETURN_TRIBUTE
        (t,) = g.tributes
        assert (t.payer, t.receiver) == (3, 0)
        assert len(g.hands[0]) == 28 and len(g.hands[3]) == 26
        with pytest.raises(IllegalAction):
            g.return_tribute(0, card("BJ") if card("BJ") in g.hands[0] else 10**6)
        ret = g.returnable_cards(0)[0]
        g.return_tribute(0, ret)
        assert g.phase == Phase.PLAY and g.turn == 3
        assert all(len(h) == 27 for h in g.hands)


def test_double_tribute():
    for seed in range(30):
        g = _after_hand([1, 3, 0, 2], seed)
        g.start_hand()
        if g.anti_tribute:
            continue
        assert len(g.tributes) == 2
        receivers = {t.receiver for t in g.tributes}
        assert receivers == {1, 3}
        to_first = next(t for t in g.tributes if t.receiver == 1)
        to_second = next(t for t in g.tributes if t.receiver == 3)
        from guandan.cards import card_value

        assert card_value(to_first.card, g.level) >= card_value(to_second.card, g.level)
        for r in (1, 3):
            g.return_tribute(r, g.returnable_cards(r)[0])
        assert g.phase == Phase.PLAY and g.turn in (0, 2)


def test_anti_tribute_with_two_big_jokers():
    g = _after_hand([0, 1, 2, 3])
    g.start_hand()
    # Rig the deal: give seat 3 both big jokers, then redo the tribute setup.
    bj = [card("BJ", 0), card("BJ", 1)]
    for s in range(4):
        for c in bj:
            if c in g.hands[s]:
                g.hands[s].remove(c)
                g.hands[3].append(c)
    g.tributes, g.pending_returns, g.anti_tribute = [], {}, False
    g._setup_tribute([0, 1, 2, 3])
    assert g.anti_tribute and g.phase == Phase.PLAY and g.turn == 0

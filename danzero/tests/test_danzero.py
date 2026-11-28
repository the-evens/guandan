import numpy as np
import torch
from danzero.features import (
    COUNTS,
    HAND,
    INPUT_DIM,
    LEVELS,
    PARTNER,
    STATE_DIM,
    TO_BEAT,
    UNSEEN,
    WILD,
    encode_actions,
    encode_state,
)
from danzero.model import QNetwork, load_checkpoint, save_checkpoint
from danzero.selfplay import hand_reward, play_episode
from danzero.train import Buffer, corrected_q
from guandan import Game, Phase
from guandan.cards import ACE
from guandan_bots import BOTS
from guandan_bots.runner import play_game

from danzero import DanZeroAgent


def _game_in_play(seed=0):
    g = Game(seed=seed)
    g.start_hand()
    assert g.phase == Phase.PLAY
    return g


def test_state_layout_and_card_conservation():
    g = _game_in_play()
    seat = g.turn
    s = encode_state(g.observation(seat))
    assert s.shape == (STATE_DIM,) == (513,)
    assert s[HAND : HAND + 54].sum() == 27
    assert s[UNSEEN : UNSEEN + 54].sum() == 108 - 27
    assert not s[TO_BEAT : TO_BEAT + 54].any()  # leading
    for i in range(3):
        assert s[COUNTS + 28 * i + 27] == 1
    assert s[LEVELS : LEVELS + 13].sum() == 1 and s[LEVELS + 26] == 1  # level 2
    assert s[WILD] == int(any(c % 54 == 1 for c in g.hands[seat]))  # 2H wild at level 2

    move = g.legal_moves(seat)[0]
    g.play_move(seat, move)
    nxt = g.turn
    s2 = encode_state(g.observation(nxt))
    assert s2[TO_BEAT : TO_BEAT + 54].sum() == len(move.cards)
    hand = s2[HAND : HAND + 54].sum()
    assert hand + s2[UNSEEN : UNSEEN + 54].sum() + len(move.cards) == 108


def test_partner_out_is_minus_one():
    g = _game_in_play()
    seat = g.turn
    g.finished.append((seat + 2) % 4)
    s = encode_state(g.observation(seat))
    assert (s[PARTNER : PARTNER + 54] == -1).all()


def test_action_encoding_pass_is_zero():
    g = _game_in_play()
    moves = g.legal_moves(g.turn)[:3]
    a = encode_actions([*moves, None])
    assert a.shape == (4, 54)
    assert [int(r.sum()) for r in a[:3]] == [len(m.cards) for m in moves]
    assert not a[3].any()


def test_hand_reward_signs_and_level_a_rule():
    g = Game(seed=1)
    g.levels = [ACE, 5]
    g.level_team = 0
    g.start_hand()
    while g.phase == Phase.PLAY:
        moves = g.legal_moves(g.turn)
        if g.can_pass(g.turn):
            g.pass_turn(g.turn)
        else:
            g.play_move(g.turn, min(moves, key=lambda m: len(m.cards)))
    r = hand_reward(g, 0, [ACE, 5])
    res = g.results[-1]
    assert r[0] == r[2] == -r[1] == -r[3]
    partner_last = res.finish.index((res.finish[0] + 2) % 4) == 3
    if res.winning_team == 0 and partner_last:
        assert r == [0.0] * 4
    else:
        assert abs(r[0]) == res.gain


def test_self_play_produces_labelled_samples():
    agents = [DanZeroAgent(model=QNetwork().eval(), epsilon=0.1, seed=i) for i in range(4)]
    hands = list(play_episode(agents, seed=0, max_hands=2))
    assert hands
    for h in hands:
        assert h.x.shape[1] == INPUT_DIM and h.x.dtype == np.int8
        assert len(h.x) == len(h.q) == len(h.r)
        assert set(np.unique(np.abs(h.r))) <= {0.0, 1.0, 2.0, 3.0}


def test_corrected_q_clips_ratio():
    ql = torch.tensor([2.0, 0.5, 1.0, 0.3])
    qa = torch.tensor([1.0, 1.0, 1.0, 0.0])
    out = corrected_q(ql, qa, lam=0.2, eps=0.05)
    assert torch.allclose(out, torch.tensor([1.2, 0.8, 1.0, 0.3]))
    assert torch.equal(corrected_q(ql, qa, lam=0, eps=0.05), ql)


def test_buffer_wraps():
    b = Buffer(5)
    b.add(np.ones((7, INPUT_DIM), np.int8), np.arange(7, dtype=np.float32), np.zeros(7, np.float32))
    assert b.size == 5 and b.pos == 2
    assert sorted(b.q.tolist()) == [2, 3, 4, 5, 6]


def test_checkpoint_roundtrip_and_bot_registration(tmp_path):
    m = QNetwork()
    save_checkpoint(m, tmp_path / "m.pt", step=3)
    m2, meta = load_checkpoint(tmp_path / "m.pt")
    assert meta["step"] == 3
    x = torch.zeros(2, INPUT_DIM)
    assert torch.allclose(m(x), m2(x))
    assert BOTS["danzero"] is DanZeroAgent
    agents = [DanZeroAgent(model=m2, seed=i) for i in range(4)]
    game = play_game(agents, seed=0, max_hands=1)
    assert game.hand_number >= 1


def test_wild_flags():
    from danzero.features import wild_flags

    # level 2: hearts 2 (face 1) is wild. Hand: wild + 5S 5C 5D 5S(second deck)
    five = [(5 - 2) * 4 + s for s in (0, 2, 3)] + [54 + (5 - 2) * 4]
    f = wild_flags([1, *five], level=2)
    assert f[0] == 1 and f[1] == 0
    assert f[2 + 6] == 1  # bomb with a wild
    assert f[10] == 0 and f[11] == 1  # natural 4-bomb exists, wild makes a 5-bomb
    assert not wild_flags(five, level=2).any()

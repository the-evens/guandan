"""State and action features from DanZero (Lu et al., 2022, arXiv:2210.17087), section IV-A.

Every set of cards is a 54-dim vector of counts in {0, 1, 2}, indexed by face
(``card % 54``: 0..51 = rank 2..A x suit S,H,C,D, 52 = small joker, 53 = big joker).

The state is 513 dims, seen from one player. The paper lists the components;
the ordering follows the authors' released code (github.com/AltmanD/guandan_mcc,
``actor_n/game.py``):

=========  ====  ==============================================================
range      dims  meaning
=========  ====  ==============================================================
0-53        54   our current hand
54-65       12   wild-card flags (see ``wild_flags``)
66-119      54   cards not seen yet: neither in our hand nor played
120-173     54   the combo we must beat (zeros when we lead)
174-227     54   partner's latest move this hand (zeros if pass / none; -1 if out)
228-389    162   cards played this hand by next, partner, previous player
390-473     84   cards left for next, partner, previous player (28-way one-hot)
474-512     39   our level, opponents' level, current level (13-way one-hot each)
=========  ====  ==============================================================

The action is the 54-dim count vector of the cards played (pass = zeros), so the
network input is 513 + 54 = 567 dims.

Where the released code and the paper disagree we follow the paper: dims
120-173 hold the combo to beat, as the paper says, while the code stores the
most recent action of any player, which is all zeros right after a pass.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

import numpy as np
from guandan import ComboType, Move, is_wild
from guandan.movegen import all_moves

STATE_DIM = 513
ACTION_DIM = 54
INPUT_DIM = STATE_DIM + ACTION_DIM

HAND, WILD, UNSEEN, TO_BEAT, PARTNER = 0, 54, 66, 120, 174
PLAYED, COUNTS, LEVELS = 228, 390, 474
N_WILD_FLAGS = 12
MAX_CARDS = 27

WILD_COMBOS = (
    ComboType.PAIR,
    ComboType.TRIPLE,
    ComboType.FULL_HOUSE,
    ComboType.STRAIGHT,
    ComboType.TUBE,
    ComboType.PLATE,
    ComboType.BOMB,
    ComboType.STRAIGHT_FLUSH,
)
_FULL = np.full(54, 2, dtype=np.int8)  # two decks: every face appears twice


def card_vector(cards: Iterable[int], out: np.ndarray | None = None) -> np.ndarray:
    v = np.zeros(54, dtype=np.int8) if out is None else out
    for c in cards:
        v[c % 54] += 1
    return v


def _level_slot(level: int) -> int:
    return level - 2  # 2..14 -> 0..12


def wild_flags(hand: Sequence[int], level: int, moves: Sequence[Move] | None = None) -> np.ndarray:
    """12 flags, all zero without wilds.

    0: holds a wild; 1: holds both wilds; 2-9: a wild can help form a pair,
    triple, full house, straight, tube, plate, bomb, straight flush;
    10: wilds make a bomb when none exists without them; 11: wilds make a
    bigger bomb than the best natural one.
    """
    f = np.zeros(N_WILD_FLAGS, dtype=np.int8)
    n_wild = sum(1 for c in hand if is_wild(c, level))
    if not n_wild:
        return f
    f[0] = 1
    f[1] = int(n_wild >= 2)
    if moves is None:
        moves = all_moves(list(hand), level)
    usable = set()
    best_natural = best_wild = 0
    for m in moves:
        uses_wild = any(is_wild(c, level) for c in m.cards)
        if uses_wild and len(m.cards) > 1:
            usable.add(m.combo.type)
        if m.combo.type == ComboType.BOMB:
            if uses_wild:
                best_wild = max(best_wild, m.combo.size)
            else:
                best_natural = max(best_natural, m.combo.size)
    for i, t in enumerate(WILD_COMBOS):
        f[2 + i] = int(t in usable)
    f[10] = int(best_wild > 0 and best_natural == 0)
    f[11] = int(best_wild > best_natural)
    return f


def encode_state(obs: dict, moves: Sequence[Move] | None = None) -> np.ndarray:
    """Encode ``Game.observation(seat)`` as the 513-dim DanZero state vector.

    ``moves`` may be every move the hand can form (``all_moves``); it is only
    used for the wild-card flags and is computed when needed if omitted.
    """
    s = np.zeros(STATE_DIM, dtype=np.int8)
    seat = obs["seat"]
    level = obs["level"]
    hand = obs["hand"]
    card_vector(hand, s[HAND : HAND + 54])

    played = np.zeros((4, 54), dtype=np.int8)
    for p in obs["hand_plays"]:
        if p["cards"]:
            card_vector(p["cards"], played[p["seat"]])
    s[UNSEEN : UNSEEN + 54] = _FULL - s[HAND : HAND + 54] - played.sum(axis=0)

    last = obs["last_play"]
    if last is not None:
        card_vector(last["cards"], s[TO_BEAT : TO_BEAT + 54])

    partner = (seat + 2) % 4
    if partner in obs["finished"]:
        s[PARTNER : PARTNER + 54] = -1
    else:
        for p in reversed(obs["hand_plays"]):
            if p["seat"] == partner:
                if p["cards"]:
                    card_vector(p["cards"], s[PARTNER : PARTNER + 54])
                break

    counts = obs["card_counts"]
    for i in range(3):
        other = (seat + 1 + i) % 4
        s[PLAYED + 54 * i : PLAYED + 54 * (i + 1)] = played[other]
        s[COUNTS + 28 * i + min(counts[other], MAX_CARDS)] = 1

    team = seat % 2
    levels = obs["levels"]
    s[LEVELS + _level_slot(levels[team])] = 1
    s[LEVELS + 13 + _level_slot(levels[1 - team])] = 1
    s[LEVELS + 26 + _level_slot(level)] = 1

    s[WILD : WILD + N_WILD_FLAGS] = wild_flags(hand, level, moves)
    return s


def encode_actions(actions: Sequence[Move | None]) -> np.ndarray:
    """One 54-dim row per candidate action; ``None`` (pass) is all zeros."""
    a = np.zeros((len(actions), ACTION_DIM), dtype=np.int8)
    for i, m in enumerate(actions):
        if m is not None:
            card_vector(m.cards, a[i])
    return a


def batch_inputs(state: np.ndarray, actions: np.ndarray) -> np.ndarray:
    """Concatenate the state with each action row -> (n_actions, 567)."""
    n = actions.shape[0]
    return np.concatenate([np.broadcast_to(state, (n, STATE_DIM)), actions], axis=1)

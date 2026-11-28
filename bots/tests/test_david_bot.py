from guandan import Game, Phase
from guandan.cards import SUITS
from guandan.combos import Combo, ComboType
from guandan.movegen import legal_moves
from guandan_bots import DavidBot, StevenBot
from guandan_bots.david_bot import _View
from guandan_bots.runner import step

_RANKS = {"J": 11, "Q": 12, "K": 13, "A": 14}
LEVEL = 2  # wilds are the two 2 of hearts ("2H")


def cards(spec: str) -> list[int]:
    out, seen = [], {}
    for n in spec.split():
        d = seen.get(n, 0)
        seen[n] = d + 1
        if n in ("SJ", "BJ"):
            out.append(d * 54 + (52 if n == "SJ" else 53))
            continue
        r = 10 if n[:-1] == "T" else _RANKS.get(n[:-1]) or int(n[:-1])
        out.append(d * 54 + (r - 2) * 4 + SUITS.index(n[-1]))
    return out


def obs(hand: list[int], last: dict | None = None, played: list[int] = (), counts=None) -> dict:
    return {
        "hand": hand,
        "level": LEVEL,
        "seat": 0,
        "last_play": last,
        "hand_plays": [{"cards": list(played)}],
        "card_counts": counts or [len(hand), 27, 27, 27],
    }


def play(hand: str, last: dict | None = None, **kw):
    h = cards(hand)
    to_beat = None
    if last is not None:
        c = last["combo"]
        to_beat = Combo(ComboType(c["type"]), c["key"], c["size"])
    return DavidBot().act(obs(h, last, **kw), legal_moves(h, LEVEL, to_beat), last is not None)


def single(key: int, seat: int = 1) -> dict:
    return {"seat": seat, "pass": False, "combo": {"type": "single", "key": key, "size": 1}}


def plan_types(hand: str) -> list[str]:
    return sorted(m.combo.type.value for m in _View(obs(cards(hand))).moves)


def test_plan_uses_fewest_combos():
    # 3-4-5-6-7 straight + pair of 9s, rather than five singles and a pair.
    assert plan_types("3S 4H 5C 6D 7S 9S 9H") == ["pair", "straight"]
    # 333 + 44 is one full house.
    assert plan_types("3S 3H 3C 4D 4S") == ["full_house"]


def test_lead_plays_biggest_combo_lowest_first():
    m = play("3S 4H 5C 6D 7S 9S 9H TC TD JS JH KD QS")
    assert m.combo.size == 6 and m.combo.type == "tube"


def test_lead_singles_once_in_control():
    # Both big jokers are ours and nothing else beats them: lead the low single.
    m = play("3S BJ BJ 9S 9H")
    assert m.combo.type == "single" and m.combo.key == 3


def test_follow_does_not_beat_partner():
    assert play("9S KD", single(5, seat=2)) is None


def test_follow_prefers_whole_piece():
    # Beat a 4: the lone K is a whole piece; a 5 would break the straight.
    m = play("5S 6H 7C 8D 9S KD", single(4))
    assert m.combo.key == 13


def test_saves_bombs_until_the_end():
    hand = "9S 9H 9C 9D 3S 5D 7C JD"
    assert play(hand, single(14)) is None
    m = play(hand, single(14), counts=[8, 4, 27, 27])
    assert m is not None and m.combo.type == "bomb"


def test_full_games_terminate():
    for seed in range(3):
        game = Game(seed=seed)
        agents = [DavidBot(), StevenBot(), DavidBot(), StevenBot()]
        steps = 0
        while game.phase != Phase.GAME_OVER:
            step(game, agents)
            steps += 1
            assert steps < 200_000

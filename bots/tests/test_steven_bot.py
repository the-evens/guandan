from guandan import Game, Phase
from guandan.cards import SUITS
from guandan.combos import Combo, ComboType
from guandan.movegen import legal_moves
from guandan_bots import StevenBot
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


def play(hand: str, last: dict | None = None, bot: StevenBot | None = None):
    h = cards(hand)
    to_beat = None
    if last is not None:
        c = last["combo"]
        to_beat = Combo(ComboType(c["type"]), c["key"], c["size"])
    obs = {"hand": h, "level": LEVEL, "seat": 0, "last_play": last, "hand_number": 1}
    return (bot or StevenBot()).act(obs, legal_moves(h, LEVEL, to_beat), last is not None)


def single(key: int, seat: int = 1) -> dict:
    return {"seat": seat, "pass": False, "combo": {"type": "single", "key": key, "size": 1}}


def test_lead_plays_most_cards_then_lowest():
    m = play("3S 3H 4C 4D 5S 5H 9S 9H TC TD JS JH KD")
    assert m.combo.type == "tube" and m.combo.key == 3


def test_lead_avoids_bombs_while_other_moves_exist():
    m = play("7S 7H 7C 7D 9S")
    assert m.combo.type == "single" and m.combo.key == 9


def test_lead_plays_bomb_when_only_bombs_left():
    m = play("7S 7H 7C 7D 7S")
    assert m.combo.type == "bomb" and m.combo.size == 5


def test_wild_completes_a_bomb_and_is_kept_for_it():
    # 888 + wild is a bomb, so neither the 8s nor the wild may go into another combo.
    m = play("8S 8H 8C 2H 5S 6S 7S 9D TD")
    assert m.combo.type == "single" and m.combo.key == 5


def test_follow_does_not_beat_partner():
    assert play("9S KD", single(5, seat=2)) is None


def test_follow_may_split_pairs():
    m = play("8S 8H 3D", single(6))
    assert m.combo.type == "single" and m.combo.key == 8


def test_follow_never_splits_bombs():
    # A single 9 would beat the 6, but only by breaking the bomb.
    assert play("9S 9H 9C 9D 3S", single(6)) is None


def test_bombs_on_second_stuck_turn():
    bot = StevenBot()
    assert play("9S 9H 9C 9D 3S", single(13), bot) is None
    m = play("9S 9H 9C 9D 3S", single(13), bot)
    assert m.combo.type == "bomb"


def test_follow_prefers_fewest_stragglers():
    # A 6 from the triple is the weakest beat but leaves two lone cards; the 9 leaves one.
    m = play("6S 6H 6C 9S KD", single(4))
    assert m.combo.key == 9


def test_full_games_terminate():
    for seed in range(5):
        game = Game(seed=seed)
        agents = [StevenBot() for _ in range(4)]
        steps = 0
        while game.phase != Phase.GAME_OVER:
            step(game, agents)
            steps += 1
            assert steps < 200_000

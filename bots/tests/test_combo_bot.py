from guandan import Game, Phase
from guandan.cards import SUITS
from guandan.movegen import legal_moves
from guandan_bots import ComboBot
from guandan_bots.runner import step

_RANKS = {"J": 11, "Q": 12, "K": 13, "A": 14}
LEVEL = 2  # wilds are the 2 of hearts; the hands below avoid 2s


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


def obs(hand: list[int], last_play: dict | None = None, seat: int = 0) -> dict:
    return {"hand": hand, "level": LEVEL, "seat": seat, "last_play": last_play}


def play(hand: str, last: dict | None = None):
    h = cards(hand)
    to_beat = None
    if last is not None:
        from guandan.combos import Combo, ComboType

        c = last["combo"]
        to_beat = Combo(ComboType(c["type"]), c["key"], c["size"])
    moves = legal_moves(h, LEVEL, to_beat)
    return ComboBot().act(obs(h, last), moves, last is not None)


def single(key: int, seat: int = 1) -> dict:
    return {"seat": seat, "pass": False, "combo": {"type": "single", "key": key, "size": 1}}


def test_lead_plays_longest_combo():
    m = play("3S 4H 5C 6D 7S 9S 9H KD")
    assert m.combo.type == "straight"


def test_lead_avoids_bombs_while_other_moves_exist():
    m = play("7S 7H 7C 7D 9S")
    assert m.combo.type == "single" and m.combo.key == 9


def test_lead_plays_bomb_when_only_bombs_left():
    m = play("7S 7H 7C 7D 7S")
    assert m.combo.type == "bomb" and m.combo.size == 5


def test_follow_does_not_beat_partner():
    assert play("9S KD", single(5, seat=2)) is None


def test_follow_does_not_split_pairs_or_bombs():
    # Only a single 8 (from a pair) or a 9 (from a bomb) could beat the 6.
    assert play("8S 8H 9S 9H 9C 9D", single(6)) is None


def test_follow_does_not_bomb_a_non_bomb():
    assert play("3S 9S 9H 9C 9D", single(13)) is None


def test_follow_prefers_fewest_stragglers():
    # A 6 from the triple is the weakest beat but leaves two lone cards; the 9 leaves one.
    m = play("6S 6H 6C 9S KD", single(4))
    assert m.combo.key == 9


def test_full_games_terminate():
    for seed in range(5):
        game = Game(seed=seed)
        agents = [ComboBot() for _ in range(4)]
        steps = 0
        while game.phase != Phase.GAME_OVER:
            step(game, agents)
            steps += 1
            assert steps < 200_000

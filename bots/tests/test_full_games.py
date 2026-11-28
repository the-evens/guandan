from guandan import Phase, classify
from guandan.cards import NUM_CARDS
from guandan_bots import RandomBot
from guandan_bots.runner import step


def test_random_games_terminate_and_conserve_cards():
    for seed in range(20):
        agents = [RandomBot(seed * 10 + i) for i in range(4)]
        from guandan import Game

        game = Game(seed=seed)
        steps = 0
        while game.phase != Phase.GAME_OVER:
            step(game, agents)
            steps += 1
            assert steps < 200_000
            played = sum(len(p.cards) for p in game.hand_plays)
            assert sum(len(h) for h in game.hands) + played == NUM_CARDS
            for p in game.trick:
                if p.combo is not None:
                    assert p.combo in classify(list(p.cards), game.level)
        assert game.winner in (0, 1)
        assert game.levels[game.winner] == 14
        assert game.results[-1].game_won


def test_observation_hides_other_hands():
    from guandan import Game

    game = Game(seed=3)
    game.start_hand()
    for seat in range(4):
        obs = game.observation(seat)
        assert sorted(obs["hand"]) == sorted(game.hands[seat])
        others = {c for s in range(4) if s != seat for c in game.hands[s]}
        assert not others & set(obs["hand"])
        text = repr({k: v for k, v in obs.items() if k != "hand"})
        assert "hands" not in text
    assert game.observation(None)["hand"] == []

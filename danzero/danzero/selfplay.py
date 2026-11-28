"""Self-play episodes and rewards (DanZero section IV-B, "Actor").

One episode is a full game (several hands). Every decision in a hand is a sample
(x, Q_actor(x)); when the hand ends, each sample is labelled with the hand's
reward for that player's team:

* winners get +3 / +2 / +1 when the Banker's partner finished 2nd / 3rd / 4th,
  losers get the negation;
* if the hand was played at the winning team's level A and the Banker's partner
  came last, the team does not win the game, so the reward is 0.

Hands where a player has a single legal action produce no sample. Tribute is
handled by rules and is not learned.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from guandan import Game, Phase
from guandan.cards import ACE

from .agent import DanZeroAgent, candidate_actions


@dataclass
class HandSamples:
    """All samples from one hand: inputs (n, 567) int8, actor Q (n,), reward (n,)."""

    x: np.ndarray
    q: np.ndarray
    r: np.ndarray


def hand_reward(game: Game, level_team_before: int, levels_before: list[int]) -> list[float]:
    """Reward per seat for the hand that just finished."""
    res = game.results[-1]
    win = res.winning_team
    partner_place = res.finish.index((res.finish[0] + 2) % 4)
    gain = float(res.gain)
    if levels_before[win] == ACE and level_team_before == win and partner_place == 3:
        gain = 0.0
    return [gain if s % 2 == win else -gain for s in range(4)]


def play_episode(agents: list[DanZeroAgent], seed: int | None = None, max_hands: int = 100):
    """Play one self-play game; yields a ``HandSamples`` per finished hand."""
    game = Game(seed=seed)
    while game.phase != Phase.GAME_OVER and game.hand_number < max_hands:
        game.start_hand()
        level_team, levels = game.level_team, list(game.levels)
        xs: list[list[np.ndarray]] = [[], [], [], []]
        qs: list[list[float]] = [[], [], [], []]
        while game.phase == Phase.RETURN_TRIBUTE:
            seat = min(game.pending_returns)
            card = agents[seat].tribute_return(game.observation(seat), game.returnable_cards(seat))
            game.return_tribute(seat, card)
        while game.phase == Phase.PLAY:
            seat = game.turn
            actions = candidate_actions(game.legal_moves(seat), game.can_pass(seat))
            if len(actions) == 1:
                move = actions[0]
            else:
                i, x, q = agents[seat].choose(game.observation(seat), actions)
                xs[seat].append(x[i])
                qs[seat].append(float(q[i]))
                move = actions[i]
            if move is None:
                game.pass_turn(seat)
            else:
                game.play_move(seat, move)
        rewards = hand_reward(game, level_team, levels)
        x = [row for s in range(4) for row in xs[s]]
        if not x:
            continue
        yield HandSamples(
            x=np.stack(x),
            q=np.array([v for s in range(4) for v in qs[s]], dtype=np.float32),
            r=np.array([rewards[s] for s in range(4) for _ in xs[s]], dtype=np.float32),
        )

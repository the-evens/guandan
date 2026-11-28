"""Run bot-only games headlessly (used by tests and scripts/simulate.py)."""

from __future__ import annotations

from collections.abc import Sequence

from guandan import Game, Phase

from .base import Agent


def step(game: Game, agents: Sequence[Agent]) -> None:
    """Make exactly one bot decision (or start the next hand)."""
    if game.phase == Phase.HAND_OVER:
        game.start_hand()
    elif game.phase == Phase.RETURN_TRIBUTE:
        seat = min(game.pending_returns)
        obs = game.observation(seat)
        game.return_tribute(seat, agents[seat].tribute_return(obs, game.returnable_cards(seat)))
    elif game.phase == Phase.PLAY:
        seat = game.turn
        moves = game.legal_moves(seat)
        move = agents[seat].act(game.observation(seat), moves, game.can_pass(seat))
        if move is None:
            game.pass_turn(seat)
        else:
            game.play_move(seat, move)


def play_game(agents: Sequence[Agent], seed: int | None = None, max_hands: int = 500) -> Game:
    game = Game(seed=seed)
    while game.phase != Phase.GAME_OVER and game.hand_number <= max_hands:
        step(game, agents)
    return game

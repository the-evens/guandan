"""DanZero as a ``guandan_bots.Agent``: epsilon-greedy over Q(s, a) of the legal actions."""

from __future__ import annotations

import functools
import os
import random
from collections import Counter
from pathlib import Path

import numpy as np
import torch
from guandan import Move, is_wild
from guandan.cards import card_value, rank
from guandan.movegen import all_moves
from guandan_bots import Agent

from .features import batch_inputs, encode_actions, encode_state
from .model import QNetwork, load_checkpoint

DEFAULT_CHECKPOINT = Path(__file__).parent / "checkpoints" / "danzero.pt"


@functools.cache
def _load_shared(path: str) -> QNetwork:
    """One model per checkpoint path, shared by every bot seat in the process."""
    return load_checkpoint(path)[0] if Path(path).exists() else QNetwork().eval()


def heuristic_tribute_return(obs: dict, options: list[int]) -> int:
    """The paper plays the tribute phase with hand-written rules (section IV-B).

    Give back the card that hurts least: never a wild if avoidable, prefer a card
    whose rank we hold the fewest of (it breaks no pair/triple/bomb), then the lowest.
    """
    level = obs["level"]
    counts = Counter(rank(c) for c in obs["hand"] if not is_wild(c, level))

    def cost(c: int) -> tuple[int, int, int]:
        return (int(is_wild(c, level)), counts[rank(c)], card_value(c, level))

    return min(options, key=cost)


def candidate_actions(legal: list[Move], can_pass: bool) -> list[Move | None]:
    return [*legal, None] if can_pass else list(legal)


class DanZeroAgent(Agent):
    name = "DanZero"

    def __init__(
        self,
        seed: int | None = None,
        model: QNetwork | None = None,
        epsilon: float = 0.0,
        checkpoint: str | Path | None = None,
    ):
        if model is None:
            path = Path(checkpoint or os.environ.get("DANZERO_CHECKPOINT", DEFAULT_CHECKPOINT))
            model = _load_shared(str(path.resolve()))
        self.model = model
        self.epsilon = epsilon
        self.rng = random.Random(seed)

    @torch.no_grad()
    def q_values(self, obs: dict, actions: list[Move | None]) -> tuple[np.ndarray, np.ndarray]:
        """Returns (network inputs as int8, Q values) for each candidate action."""
        hand = obs["hand"]
        level = obs["level"]
        moves = all_moves(hand, level) if any(is_wild(c, level) for c in hand) else None
        x = batch_inputs(encode_state(obs, moves), encode_actions(actions))
        q = self.model(torch.from_numpy(x).float()).numpy()
        return x, q

    def choose(self, obs: dict, actions: list[Move | None]) -> tuple[int, np.ndarray, np.ndarray]:
        x, q = self.q_values(obs, actions)
        if len(actions) > 1 and self.rng.random() < self.epsilon:
            i = self.rng.randrange(len(actions))
        else:
            i = int(np.argmax(q))
        return i, x, q

    def act(self, obs: dict, legal_moves: list[Move], can_pass: bool) -> Move | None:
        actions = candidate_actions(legal_moves, can_pass)
        if len(actions) == 1:
            return actions[0]
        return actions[self.choose(obs, actions)[0]]

    def tribute_return(self, obs: dict, options: list[int]) -> int:
        return heuristic_tribute_return(obs, options)

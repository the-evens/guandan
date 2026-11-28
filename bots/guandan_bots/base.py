from __future__ import annotations

from abc import ABC, abstractmethod

from guandan import Move


class Agent(ABC):
    """A bot sees only its own observation (``Game.observation(seat)``)."""

    name = "bot"

    @abstractmethod
    def act(self, obs: dict, legal_moves: list[Move], can_pass: bool) -> Move | None:
        """Return a move to play, or None to pass (only allowed when ``can_pass``)."""

    @abstractmethod
    def tribute_return(self, obs: dict, options: list[int]) -> int:
        """Pick a card from ``options`` to give back after receiving tribute."""

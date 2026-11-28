"""Bots that play Guandan through the same interface the server uses."""

from .base import Agent
from .hint_bot import HintBot, weakest_move
from .random_bot import RandomBot

BOTS: dict[str, type[Agent]] = {"random": RandomBot, "hint": HintBot}

__all__ = ["BOTS", "Agent", "HintBot", "RandomBot", "weakest_move"]

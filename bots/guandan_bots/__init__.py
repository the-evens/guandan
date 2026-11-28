"""Bots that play Guandan through the same interface the server uses."""

from .base import Agent
from .combo_bot import ComboBot
from .hint_bot import HintBot, weakest_move
from .random_bot import RandomBot

BOTS: dict[str, type[Agent]] = {"random": RandomBot, "hint": HintBot, "combo": ComboBot}

__all__ = ["BOTS", "Agent", "ComboBot", "HintBot", "RandomBot", "weakest_move"]

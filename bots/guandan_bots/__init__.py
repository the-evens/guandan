"""Bots that play Guandan through the same interface the server uses."""

from .base import Agent
from .david_bot import DavidBot
from .greedy_bot import GreedyBot
from .hint_bot import HintBot, weakest_move
from .random_bot import RandomBot
from .steven_bot import StevenBot

BOTS: dict[str, type[Agent]] = {
    "random": RandomBot,
    "hint": HintBot,
    "greedy": GreedyBot,
    "steven": StevenBot,
    "david": DavidBot,
}

__all__ = [
    "BOTS",
    "Agent",
    "DavidBot",
    "GreedyBot",
    "HintBot",
    "RandomBot",
    "StevenBot",
    "weakest_move",
]

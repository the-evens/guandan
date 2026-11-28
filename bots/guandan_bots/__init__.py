"""Bots that play Guandan through the same interface the server uses."""

from .base import Agent
from .greedy_bot import GreedyBot
from .random_bot import RandomBot

BOTS: dict[str, type[Agent]] = {"random": RandomBot, "greedy": GreedyBot}

__all__ = ["BOTS", "Agent", "GreedyBot", "RandomBot"]

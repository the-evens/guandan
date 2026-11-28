"""Bots that play Guandan through the same interface the server uses."""

from .base import Agent
from .random_bot import RandomBot

BOTS: dict[str, type[Agent]] = {"random": RandomBot}

__all__ = ["BOTS", "Agent", "RandomBot"]

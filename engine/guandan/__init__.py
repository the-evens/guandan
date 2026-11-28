"""Guandan rules engine: pure Python, no I/O."""

from .cards import card_name, face, is_wild
from .combos import Combo, ComboType, beats, classify
from .game import AmbiguousPlay, Game, IllegalAction, Phase, partner_of, team_of
from .movegen import Move, all_moves, legal_moves

__all__ = [
    "AmbiguousPlay",
    "Combo",
    "ComboType",
    "Game",
    "IllegalAction",
    "Move",
    "Phase",
    "all_moves",
    "beats",
    "card_name",
    "classify",
    "face",
    "is_wild",
    "legal_moves",
    "partner_of",
    "team_of",
]

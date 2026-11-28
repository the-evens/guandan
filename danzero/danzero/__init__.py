"""DanZero: a Deep Monte-Carlo self-play agent for Guandan (Lu et al., arXiv:2210.17087).

Importing this package registers ``"danzero"`` in ``guandan_bots.BOTS``.
"""

from guandan_bots import BOTS

from .agent import DanZeroAgent

BOTS["danzero"] = DanZeroAgent

__all__ = ["DanZeroAgent"]

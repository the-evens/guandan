"""Head-to-head evaluation: team A (seats 0 & 2) vs team B (seats 1 & 3), full games.

Seats are swapped every other game so neither side keeps a positional edge.

    uv run python -m danzero.evaluate --a danzero --b greedy --games 200
    uv run python -m danzero.evaluate --a path/to/ckpt.pt --b random
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import torch
from guandan_bots import BOTS, Agent
from guandan_bots.runner import play_game

from . import DanZeroAgent
from .model import load_checkpoint


def make_agent(spec: str, seed: int) -> Agent:
    if spec.endswith(".pt") or Path(spec).is_file():
        return DanZeroAgent(model=load_checkpoint(spec)[0], seed=seed)
    return BOTS[spec](seed=seed)


def evaluate(a: str, b: str, games: int, seed: int = 0) -> dict:
    wins = hands = 0
    for g in range(games):
        flip = g % 2 == 1
        specs = [b, a, b, a] if flip else [a, b, a, b]
        agents = [make_agent(s, seed * 10_000 + g * 4 + i) for i, s in enumerate(specs)]
        game = play_game(agents, seed=seed * 10_000 + g)
        a_team = 1 if flip else 0
        wins += int(game.winner == a_team)
        hands += game.hand_number
    return {"games": games, "a_wins": wins, "win_rate": wins / games, "hands": hands}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", default="danzero", help="bot name or checkpoint path")
    ap.add_argument("--b", default="greedy", help="bot name or checkpoint path")
    ap.add_argument("--games", type=int, default=100)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    torch.set_num_threads(1)
    t0 = time.time()
    res = evaluate(args.a, args.b, args.games, args.seed)
    print(
        f"{args.a} vs {args.b}: {res['a_wins']}/{res['games']} games "
        f"({100 * res['win_rate']:.1f}%), {res['hands']} hands, {time.time() - t0:.0f}s"
    )


if __name__ == "__main__":
    main()

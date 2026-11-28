"""Play bot-only games to smoke-test the engine.

uv run python scripts/simulate.py --games 200
"""

import argparse
import time

from guandan_bots import BOTS
from guandan_bots.runner import play_game


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=100)
    ap.add_argument("--bot", default="random", choices=sorted(BOTS))
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    wins = [0, 0]
    hands = 0
    t0 = time.time()
    for g in range(args.games):
        seed = args.seed + g
        agents = [BOTS[args.bot](seed * 4 + i) for i in range(4)]
        game = play_game(agents, seed=seed)
        wins[game.winner] += 1
        hands += game.hand_number
    dt = time.time() - t0
    print(f"{args.games} games, {hands} hands in {dt:.1f}s ({hands / dt:.0f} hands/s)")
    print(f"team 0 wins: {wins[0]}, team 1 wins: {wins[1]}")


if __name__ == "__main__":
    main()

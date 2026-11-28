"""Compare two bots as teams with duplicate games.

Each seed is played twice with the same cards: A on team 0 and B on team 1
(seats A B A B), then swapped (B A B A). The paired difference cancels deal
luck and any team-0/team-1 seat advantage.

uv run python scripts/evaluate.py --a hint --b random --seeds 2000
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from concurrent.futures import ProcessPoolExecutor

from guandan import Game, Phase
from guandan_bots import BOTS

try:
    import torch

    import danzero  # noqa: F401  (registers the "danzero" bot)

    torch.set_num_threads(1)  # one process per core already
except ImportError:
    pass
from guandan_bots.runner import play_game, step


def team0_payoff(a: str, b: str, seed: int, mode: str) -> float:
    """Team 0's payoff with bot ``a`` in seats 0 and 2 and bot ``b`` in seats 1 and 3."""
    names = [a, b, a, b]
    agents = [BOTS[n](seed * 4 + i) for i, n in enumerate(names)]
    if mode == "hand":
        # One hand from a fresh game: same deal, levels and leader in both orientations.
        game = Game(seed=seed)
        while not game.results:
            step(game, agents)
        r = game.results[0]
        return r.gain if r.winning_team == 0 else -r.gain
    game = play_game(agents, seed=seed)
    if game.phase != Phase.GAME_OVER:
        return 0.0  # hit the hand cap; count as a draw
    return 1.0 if game.winner == 0 else -1.0


def paired(args: tuple[str, str, int, str]) -> float:
    a, b, seed, mode = args
    return 0.5 * (team0_payoff(a, b, seed, mode) - team0_payoff(b, a, seed, mode))


def progress(done: int, total: int, t0: float) -> None:
    """Draw a one-line progress bar on stderr."""
    width = 30
    filled = width * done // total
    elapsed = time.time() - t0
    eta = elapsed / done * (total - done) if done else 0.0
    bar = "█" * filled + "░" * (width - filled)
    sys.stderr.write(f"\r{bar} {done}/{total} pairs  {elapsed:.0f}s elapsed, ~{eta:.0f}s left ")
    if done == total:
        sys.stderr.write("\n")
    sys.stderr.flush()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--a", default="hint", choices=sorted(BOTS))
    ap.add_argument("--b", default="random", choices=sorted(BOTS))
    ap.add_argument("--seeds", type=int, default=1000, help="number of duplicate pairs")
    ap.add_argument("--seed", type=int, default=0, help="first seed")
    ap.add_argument(
        "--mode",
        choices=["hand", "game"],
        default="hand",
        help="hand: levels gained in hand 1 (fast, low noise); game: full-game win (+1/-1)",
    )
    ap.add_argument("--workers", type=int, default=None, help="processes (default: all cores)")
    args = ap.parse_args()

    t0 = time.time()
    jobs = [(args.a, args.b, s, args.mode) for s in range(args.seed, args.seed + args.seeds)]
    d: list[float] = []
    progress(0, len(jobs), t0)
    with ProcessPoolExecutor(args.workers) as ex:
        for x in ex.map(paired, jobs, chunksize=16):
            d.append(x)
            if len(d) % 16 == 0 or len(d) == len(jobs):
                progress(len(d), len(jobs), t0)
    dt = time.time() - t0

    n = len(d)
    mean = sum(d) / n
    sd = math.sqrt(sum((x - mean) ** 2 for x in d) / (n - 1)) if n > 1 else 0.0
    se = sd / math.sqrt(n)
    unit = "levels per hand" if args.mode == "hand" else "game result (+1 win / -1 loss)"
    wins = sum(x > 0 for x in d)
    losses = sum(x < 0 for x in d)

    print(f"{args.a} vs {args.b}: {n} duplicate pairs ({2 * n} {args.mode}s) in {dt:.1f}s")
    print(f"Δ = {mean:+.3f} {unit}, 95% CI [{mean - 1.96 * se:+.3f}, {mean + 1.96 * se:+.3f}]")
    print(f"pairs won by {args.a}: {wins}, by {args.b}: {losses}, split: {n - wins - losses}")
    if args.mode == "game":
        print(f"{args.a} game win rate ≈ {0.5 + mean / 2:.1%}")


if __name__ == "__main__":
    main()

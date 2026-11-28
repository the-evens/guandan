"""Distributed Deep Monte-Carlo training (DanZero Algorithms 1 & 2).

Actor processes play self-play games with an epsilon-greedy copy of the
network and push (x, Q_actor, r) samples to the learner. Every ``sync_every``
games each actor reloads the learner's latest weights from shared memory.

The learner keeps a FIFO replay buffer and minimises

    Qp = clip(Q(x; θ_learner) / Q_actor, 1 - λ, 1 + λ) · Q_actor          (Eq. 1)
    L  = mean((Qp - r)²)                                                   (Eq. 3)

so samples whose actor-side value has drifted far from the learner stop
contributing gradient (the paper's correction for stale samples). When
|Q_actor| is tiny the ratio is meaningless, so those samples use plain DMC.

``--preset authors`` uses the hyper-parameters of the authors' released code
(github.com/AltmanD/guandan_mcc): RMSprop(lr=1e-3, eps=1e-5), ε=0.01, λ=0.65,
batch 32768, replay pool 65536. They learned much slower for us, so the
defaults are our own: Adam(lr=2e-4), ε=0.05, λ=0.2, batch 1024. The released
code computes ``(clip(Q_actor / Q_learner) - r)²``, comparing a ratio with the
reward, which looks like a bug; we implement Eq. (1) as printed.

    uv run python -m danzero.train --actors 3 --hours 1
"""

from __future__ import annotations

import argparse
import copy
import os
import queue
import time
from pathlib import Path

import numpy as np
import torch
import torch.multiprocessing as mp

from .agent import DanZeroAgent
from .features import INPUT_DIM
from .model import QNetwork, load_checkpoint, save_checkpoint
from .selfplay import play_episode

DEFAULT_OUT = Path(__file__).parent / "checkpoints" / "danzero.pt"

# Hyper-parameters of the authors' released code (AltmanD/guandan_mcc). In our
# runs they trained far slower (~0.65 learner steps/s at 16k samples/s) and the
# 30-minute checkpoint lost to RandomBot, so they are opt-in.
AUTHORS_PRESET = dict(
    optimizer="rmsprop",
    lr=1e-3,
    epsilon=0.01,
    lam=0.65,
    batch_size=32768,
    buffer=65536,
    warmup=32768,
    reuse=1.3,
    publish_every=1,
)


def corrected_q(q_learner: torch.Tensor, q_actor: torch.Tensor, lam: float, eps: float):
    """Eq. (1): clip the learner/actor ratio to [1-λ, 1+λ] and rescale by Q_actor."""
    if lam <= 0:
        return q_learner
    safe = q_actor.abs() > eps
    denom = torch.where(safe, q_actor, torch.ones_like(q_actor))
    clipped = torch.clamp(q_learner / denom, 1 - lam, 1 + lam) * q_actor
    return torch.where(safe, clipped, q_learner)


def actor_loop(rank: int, shared: QNetwork, out_q: mp.Queue, stop, args) -> None:
    torch.set_num_threads(1)
    model = QNetwork(shared.hidden)
    model.load_state_dict(shared.state_dict())
    model.eval()
    rng_seed = args.seed * 1000 + rank
    agents = [
        DanZeroAgent(model=model, epsilon=args.epsilon, seed=rng_seed * 4 + i) for i in range(4)
    ]
    games = 0
    while not stop.is_set():
        for hand in play_episode(agents, seed=rng_seed * 1_000_003 + games):
            out_q.put((hand.x, hand.q, hand.r))
            if stop.is_set():
                return
        games += 1
        if games % args.sync_every == 0:
            model.load_state_dict(shared.state_dict())


class Buffer:
    def __init__(self, capacity: int):
        self.x = np.zeros((capacity, INPUT_DIM), dtype=np.int8)
        self.q = np.zeros(capacity, dtype=np.float32)
        self.r = np.zeros(capacity, dtype=np.float32)
        self.capacity, self.size, self.pos = capacity, 0, 0

    def add(self, x: np.ndarray, q: np.ndarray, r: np.ndarray) -> None:
        for i in range(0, len(x), self.capacity):
            self._add(x[i : i + self.capacity], q[i : i + self.capacity], r[i : i + self.capacity])

    def _add(self, x, q, r) -> None:
        n = len(x)
        idx = (self.pos + np.arange(n)) % self.capacity
        self.x[idx], self.q[idx], self.r[idx] = x, q, r
        self.pos = (self.pos + n) % self.capacity
        self.size = min(self.capacity, self.size + n)

    def sample(self, n: int, rng: np.random.Generator):
        idx = rng.integers(0, self.size, n)
        return (
            torch.from_numpy(self.x[idx]).float(),
            torch.from_numpy(self.q[idx]),
            torch.from_numpy(self.r[idx]),
        )


def train(args) -> None:
    torch.manual_seed(args.seed)
    torch.set_num_threads(args.learner_threads)
    out = Path(args.out)
    step = samples = 0
    if args.resume and out.exists():
        model, ckpt = load_checkpoint(out)
        step, samples = ckpt.get("step", 0), ckpt.get("samples", 0)
        print(f"resumed from {out} at step {step}")
    else:
        model, ckpt = QNetwork(), {}
    shared = QNetwork(model.hidden)
    shared.load_state_dict(model.state_dict())
    shared.share_memory()
    device = torch.device(args.device)
    model.to(device).train()
    if args.optimizer == "rmsprop":  # as in the authors' code (guandan_agent.py)
        opt = torch.optim.RMSprop(model.parameters(), lr=args.lr, eps=1e-5)
    else:
        opt = torch.optim.Adam(model.parameters(), lr=args.lr)
    if "optimizer" in ckpt:
        opt.load_state_dict(ckpt["optimizer"])

    ctx = mp.get_context("spawn")
    data_q = ctx.Queue(maxsize=1024)
    stop = ctx.Event()
    actors = [
        ctx.Process(target=actor_loop, args=(i, shared, data_q, stop, args), daemon=True)
        for i in range(args.actors)
    ]
    for p in actors:
        p.start()

    buf = Buffer(args.buffer)
    rng = np.random.default_rng(args.seed)
    t0 = last_log = last_save = time.time()
    new_samples = 0
    losses: list[float] = []
    if args.log:
        Path(args.log).parent.mkdir(parents=True, exist_ok=True)
    log = open(args.log, "a") if args.log else None
    deadline = t0 + args.hours * 3600 if args.hours else float("inf")
    try:
        while time.time() < deadline and (not args.steps or step < args.steps):
            try:
                while True:
                    x, q, r = data_q.get(timeout=0.5 if buf.size < args.warmup else 0)
                    buf.add(x, q, r)
                    samples += len(x)
                    new_samples += len(x)
            except queue.Empty:
                pass
            # Replay ratio cap: each sample is used ~args.reuse times on average.
            if buf.size < args.warmup or new_samples * args.reuse < args.batch_size:
                time.sleep(0.01)
                continue
            new_samples -= args.batch_size / args.reuse
            x, qa, r = (t.to(device, non_blocking=True) for t in buf.sample(args.batch_size, rng))
            qp = corrected_q(model(x), qa, args.lam, args.clip_eps)
            loss = torch.mean((qp - r) ** 2)
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), args.grad_clip)
            opt.step()
            step += 1
            losses.append(loss.item())
            if step % args.publish_every == 0:
                with torch.no_grad():
                    for ps, pm in zip(shared.parameters(), model.parameters(), strict=True):
                        ps.copy_(pm.detach().cpu())
            now = time.time()
            if now - last_log > args.log_every:
                line = (
                    f"t={(now - t0) / 60:6.1f}m step={step} samples={samples} "
                    f"buffer={buf.size} loss={np.mean(losses):.4f} "
                    f"samples/s={samples / (now - t0):.0f}"
                )
                print(line, flush=True)
                if log:
                    log.write(line + "\n")
                    log.flush()
                losses.clear()
                last_log = now
            if now - last_save > args.save_every:
                _save(model, opt, out, step, samples, args)
                last_save = now
    finally:
        stop.set()
        _save(model, opt, out, step, samples, args)
        for p in actors:
            p.join(timeout=5)
            if p.is_alive():
                p.terminate()
        print(f"saved {out} (step {step}, {samples} samples)")


def _save(model, opt, out, step, samples, args) -> None:
    save_checkpoint(
        copy.deepcopy(model).cpu(),
        out,
        step=step,
        samples=samples,
        optimizer=opt.state_dict(),
        config={k: v for k, v in vars(args).items() if k != "out"},
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--actors", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--hours", type=float, default=0, help="wall-clock budget (0 = no limit)")
    ap.add_argument("--steps", type=int, default=0, help="learner steps (0 = no limit)")
    ap.add_argument("--epsilon", type=float, default=0.05)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--optimizer", choices=["rmsprop", "adam"], default="adam")
    ap.add_argument("--batch-size", type=int, default=1024)
    ap.add_argument("--buffer", type=int, default=400_000)
    ap.add_argument("--warmup", type=int, default=10_000)
    ap.add_argument("--reuse", type=float, default=4.0, help="avg. times each sample is trained on")
    ap.add_argument("--lam", type=float, default=0.2, help="λ in Eq. (1); 0 = plain DMC")
    ap.add_argument("--clip-eps", type=float, default=0.05)
    ap.add_argument("--grad-clip", type=float, default=40.0)
    ap.add_argument("--sync-every", type=int, default=1, help="actor weight sync period I (games)")
    ap.add_argument("--publish-every", type=int, default=10, help="learner steps between publishes")
    ap.add_argument("--device", default="cpu", help="learner device, e.g. cuda")
    ap.add_argument("--learner-threads", type=int, default=1)
    ap.add_argument("--log-every", type=float, default=60)
    ap.add_argument("--save-every", type=float, default=600)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--log", default="")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument(
        "--preset",
        choices=["default", "authors"],
        default="default",
        help="'authors' = hyper-parameters of the released code (overrides the flags above)",
    )
    args = ap.parse_args()
    if args.preset == "authors":
        vars(args).update(AUTHORS_PRESET)
    train(args)


if __name__ == "__main__":
    main()

# DanZero

A reimplementation of **DanZero: Mastering GuanDan Game with Reinforcement Learning**
(Lu, Zhao, Zhao, Zhou, Li — [arXiv:2210.17087](https://arxiv.org/abs/2210.17087)) on top of
this repo's rules engine.

| Paper | Here |
|---|---|
| 54-dim card vector, counts in {0,1,2} (Fig. 3) | `features.card_vector` |
| 513-dim state (§IV-A) | `features.encode_state` |
| 54-dim action, MLP over the 567-dim concat → Q(s,a) | `features.encode_actions`, `model.QNetwork` |
| Actor: self-play, ε-greedy over legal actions (Alg. 1) | `selfplay.play_episode`, `train.actor_loop` |
| Reward ±3/±2/±1 by Banker's partner's place; 0 at level A when the team can't win | `selfplay.hand_reward` |
| Learner: DMC with clipped ratio correction, Eq. (1)–(3) (Alg. 2) | `train.corrected_q`, `train.train` |
| Tribute played by heuristic rules, not learned | `agent.heuristic_tribute_return` |
| Evaluation vs rule-based bots | `evaluate.py` against `greedy` / `random` |

## State vector

| Dims | Meaning |
|---|---|
| 0–53 | our hand |
| 54–107 | cards not yet seen (not in our hand, not played) |
| 108–161 | combo to beat (zeros when leading) |
| 162–215 | partner's move in this trick (zeros for pass/none, −1 if partner is out) |
| 216–299 | cards left for next / partner / previous player, 28-way one-hot each |
| 300–461 | cards played this hand by next / partner / previous player |
| 462–501 | our level, their level, current level (13-way one-hot each) + "playing at our level" |
| 502–512 | wild flags: wilds held (0/1/2 one-hot) + whether the wilds can help form pair, triple, full house, straight, tube, plate, bomb, straight flush |

## Gaps in the paper, and what we chose

The paper leaves several things out of the text (some sit in figures or a supplement that isn't public):

- **Network widths.** Fig. 4 shows "several layers of MLP". We use 5 × 512 with tanh and a linear head (DouZero-sized).
- **Hyper-parameters** (ε, learning rate, batch size, λ) are in an appendix that isn't in the arXiv version. Defaults: ε = 0.05, Adam lr 2e-4, batch 1024, λ = 0.2.
- **Sub-layout of dims 462–512.** The paper gives the ranges (40 and 11 dims) but not how they split. The split above is our reading.
- **Eq. (1) when Q_actor ≈ 0.** The ratio blows up, so for |Q_actor| ≤ 0.05 we fall back to plain DMC (`--clip-eps`). `--lam 0` disables the correction completely.
- **Replay.** The paper's learner samples from a buffer. Ours is a FIFO ring with a replay-ratio cap (`--reuse`), so the learner can't overfit stale data while actors are slow.
- **Baselines.** The paper's 8 baselines are rule bots from a Chinese GuanDan AI competition. They aren't available here, so we compare against `GreedyBot` (a simple rule bot in `guandan_bots`) and `RandomBot`.
- **Wild-card ambiguity.** Like the paper, the action is just the card vector. When the same cards form two combos (only possible with wilds), both get the same Q and the first is played.

## Usage

Train locally (all cores but one become actors):

```bash
uv run python -m danzero.train --hours 2 --log train.log
```

Evaluate:

```bash
uv run python -m danzero.evaluate --a danzero --b greedy --games 200
```

`--a` and `--b` take a bot name (`danzero`, `greedy`, `random`) or a `.pt` checkpoint path. Team A plays seats 0 & 2, and seats are swapped every other game.

Bigger runs on [Modal](https://modal.com), with a GPU learner and about 30 CPU actors:

```bash
uv run --with 'modal[api-proxy-support]' modal run --detach scripts/modal_train.py --hours 6
```

```bash
uv run --with 'modal[api-proxy-support]' modal volume get danzero-checkpoints danzero.pt danzero/danzero/checkpoints/
```

The game server picks up `danzero` as a bot automatically. It loads `danzero/checkpoints/danzero.pt`, or `$DANZERO_CHECKPOINT` if set.

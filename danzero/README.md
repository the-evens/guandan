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

The paper lists the components. The ordering and the 12 wild flags follow the authors' released code ([AltmanD/guandan_mcc](https://github.com/AltmanD/guandan_mcc), `rl-frame/actor_n/game.py`).

| Dims | Meaning |
|---|---|
| 0–53 | our hand |
| 54–65 | wild flags: holds one / both wilds; a wild can help form a pair, triple, full house, straight, tube, plate, bomb, straight flush; wilds create a bomb; wilds enlarge the best bomb |
| 66–119 | cards not yet seen (not in our hand, not played) |
| 120–173 | combo to beat (zeros when leading) |
| 174–227 | partner's latest move this hand (zeros for pass/none, −1 if partner is out) |
| 228–389 | cards played this hand by next / partner / previous player |
| 390–473 | cards left for next / partner / previous player, 28-way one-hot each |
| 474–512 | our level, their level, current level (13-way one-hot each) |

## Gaps in the paper, and what we chose

The paper doesn't give layer widths or hyper-parameters, so we looked at the authors' code:

- **Network:** 5 × 512, tanh, linear head. We use it as is.
- **Training:** the code uses RMSprop(lr 1e-3, eps 1e-5), ε = 0.01, λ = 0.65, batch 32768, replay pool 65536. These are available as `--preset authors`, but they didn't work for us. On Modal (16k samples/s, about 0.65 learner steps/s), the 30-minute checkpoint lost to Greedy 0/100 and to Random 18/20. Our defaults (Adam lr 2e-4, ε = 0.05, λ = 0.2, batch 1024, replay ratio 4) beat Random almost always within minutes and reach about 40–50% against Greedy after 10 minutes on 4 CPUs.

Where the code and the paper disagree, we follow the paper:

- **Loss.** The code computes `(clip(Q_actor / Q_learner, 1±λ) − r)²`, comparing a ratio in [0.35, 1.65] with a reward of ±3. That looks like a bug, so we implement Eq. (1) as printed.
- **"Last move" dims.** The code stores the most recent action of anyone, which is all zeros right after a pass. We store the combo to beat, as the paper says.
- **Level A reward.** The code shifts rewards by ±1 at level A. We use the paper's rule: reward 0 when the Banker's partner finishes last at level A.

Other choices of ours:

- **Small Q_actor.** When |Q_actor| ≤ 0.05, the Eq. (1) ratio is meaningless, so we fall back to plain DMC (`--clip-eps`). `--lam 0` disables the correction completely.
- **Replay ratio.** We cap it with `--reuse`, the average number of times each sample is trained on (default 4).
- **Baselines.** The paper's 8 baselines are competition rule bots. They aren't available here, so we compare against `GreedyBot` (a simple rule bot in `guandan_bots`) and `RandomBot`.
- **Card order.** Our 54-card index orders suits S,H,C,D, where the code uses H,S,C,D. It's a fixed permutation, so it doesn't matter to the network.
- **Wild-card ambiguity.** As in the paper, the action is just the card vector. When the same cards form two combos (only possible with wilds), both get the same Q and the first is played.

## Results

We trained one run on Modal: an L4 GPU learner, 29 CPU actors, about 16k self-play samples/s, with the default hyper-parameters at batch 4096. The container restarted once, about an hour in, and training began again from scratch. The times below are wall-clock UTC, and each row is 100 full games with seats swapped every other game.

| Snapshot | vs GreedyBot |
|---|---|
| 06:15 (25 min) | 86% |
| 06:46 (55 min) | 97% |
| 07:31 (~30 min after restart) | 95% |
| 08:31 | 98% |
| 09:31 (145k steps, 149M samples) | 100% |
| 10:32 | 100% |
| 11:33 (262k steps, 268M samples) | 100% |
| 12:03 | 99% |
| 12:34 | 100% |

GreedyBot stops telling checkpoints apart after about two hours, so we also played later snapshots against earlier ones (100 games, `--seed 3`):

| Newer | Older | Newer wins |
|---|---|---|
| 06:46 | 06:15 | 69% |
| 09:31 | 06:46 | 91% |
| 10:32 | 09:31 | 66% |
| 11:33 | 09:31 | 73% |
| 12:34 | 11:33 | 62% |
| final (13:03, 348k steps, 356M samples) | 11:33 | 56% |

The bundled `checkpoints/danzero.pt` is the 12:34 snapshot, saved as weights only. Gains were flattening by the end of the 6-hour run (62%, then 56%, against the 11:33 snapshot). The paper trained for 30 days.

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

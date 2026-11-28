# Guandan 掼蛋

An online, play-with-friends version of [Guandan](https://en.wikipedia.org/wiki/Guandan): share a room link, fill empty seats with bots, and play through levels 2 → A with wild cards and tribute.

## Layout

| Path | What it is |
|---|---|
| `engine/guandan/` | Pure-Python rules engine: cards, combo classification (with wilds), legal move generation, game state machine |
| `bots/guandan_bots/` | `Agent` interface, the rule-based bots (Random, Hint, Greedy, Steven, David) and a headless game runner |
| `danzero/` | [DanZero](https://arxiv.org/abs/2210.17087) reimplementation: Deep Monte-Carlo self-play agent, trainer and evaluator. See [danzero/README.md](danzero/README.md) |
| `server/guandan_server/` | FastAPI + WebSocket server. It is the only referee: it deals, validates every move, and sends each player only their own hand |
| `web/` | React + TypeScript (Vite) client. Display only; no rules logic |
| `scripts/simulate.py` | Plays bot-only games to smoke-test the engine |
| `scripts/evaluate.py` | Compares two bots as teams with duplicate games and reports the edge with a 95% CI |
| `scripts/modal_train.py` | Runs DanZero training on Modal (GPU learner + CPU actors) |

## Run it

Needs [uv](https://docs.astral.sh/uv/) and [pnpm](https://pnpm.io/).

```bash
uv sync
```

```bash
uv run uvicorn guandan_server.main:app --reload --port 8000
```

In a second terminal:

```bash
cd web && pnpm install && pnpm dev
```

Open http://localhost:5173, create a room and send the link to friends. For a single-process setup, run `pnpm build` in `web/` and the server will also serve `web/dist` at http://localhost:8000.

`GUANDAN_BOT_DELAY` (seconds, default 0.8) sets how long bots pause before acting.

## Test

```bash
uv run pytest
```

```bash
uv run python scripts/simulate.py --games 200
```

```bash
uv run python scripts/evaluate.py --a hint --b random --seeds 2000
```

## Rules implemented

- 2 decks + 4 jokers, 27 cards each; partners sit opposite (seats 1 & 3 vs 2 & 4).
- Each team has a level (2 … A); the hand is played at the level of the team that won the last hand. Order: 2 … K, A, level card, small joker, big joker. The level card keeps its natural place in straights.
- The two hearts of the level rank are wild and stand in for any non-joker card.
- Combos: single, pair, triple, full house, 5-card straight (A high or low), 3 consecutive pairs, 2 consecutive triples. Bombs: 4 < 5 of a kind < straight flush < 6 … 10 of a kind < 4 jokers.
- If a player goes out and everyone passes, their partner leads.
- Winning team moves up 3 / 2 / 1 levels if the partner finished 2nd / 3rd / 4th. A team wins the game by winning a hand played at its level A with the partner not last.
- Tribute: last place gives their highest non-wild card to first place, who returns a card of 10 or lower. If a team finishes 3rd and 4th, both pay. No tribute if the payers hold both big jokers.

## Bots

Every bot below appears in the lobby's bot picker:

| Name | What it does |
|---|---|
| `random` | Uniformly random legal move |
| `hint` | Always plays the server's hint: the weakest legal move, preferring non-bombs |
| `greedy` | Sheds its lowest combo, never beats its partner, bombs only when an opponent is close to out |
| `steven` | Keeps bombs whole, leads its longest low combo, passes when the partner is winning, bombs only when stuck |
| `david` | Fewest-combo planner with control-based singles and late bombs |
| `danzero` | The [DanZero](danzero/README.md) reinforcement-learning agent, using the bundled checkpoint (needs torch) |

## Adding a bot

Subclass `guandan_bots.Agent` (`act` and `tribute_return`) and register it in `guandan_bots.BOTS`. It then appears in the lobby's bot picker and works with `scripts/simulate.py --bot <name>`.

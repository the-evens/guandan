"""The Guandan game state machine: deal -> tribute -> play -> score -> next hand.

Seats 0..3 play in increasing order (wrapping). Partners sit opposite:
team 0 = seats 0 & 2, team 1 = seats 1 & 3.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from enum import StrEnum

from .cards import ACE, BIG_JOKER, NUM_CARDS, card_value, is_joker, is_wild, rank, sort_key
from .combos import Combo, beats, classify
from .movegen import Move, legal_moves

HAND_SIZE = 27
MAX_RETURN_RANK = 10  # a returned tribute card must be 10 or lower
LEVEL_GAIN = {1: 3, 2: 2, 3: 1}  # partner's finishing index (0-based) -> levels gained


def team_of(seat: int) -> int:
    return seat % 2


def partner_of(seat: int) -> int:
    return (seat + 2) % 4


class Phase(StrEnum):
    RETURN_TRIBUTE = "return_tribute"
    PLAY = "play"
    HAND_OVER = "hand_over"
    GAME_OVER = "game_over"


class IllegalAction(Exception):
    pass


class AmbiguousPlay(IllegalAction):
    """The selected cards can form several legal combos; the player must pick one."""

    def __init__(self, options: list[Combo]):
        super().__init__("ambiguous play")
        self.options = options


@dataclass
class Play:
    seat: int
    combo: Combo | None  # None = pass
    cards: tuple[int, ...] = ()

    def to_json(self, level: int | None = None) -> dict:
        return {
            "seat": self.seat,
            "pass": self.combo is None,
            "combo": self.combo.to_json(level) if self.combo else None,
            "cards": list(self.cards),
        }


@dataclass
class Tribute:
    payer: int
    receiver: int
    card: int
    returned: int | None = None

    def to_json(self) -> dict:
        return {
            "payer": self.payer,
            "receiver": self.receiver,
            "card": self.card,
            "returned": self.returned,
        }


@dataclass
class HandResult:
    finish: list[int]
    winning_team: int
    gain: int
    levels_after: list[int]
    game_won: bool

    def to_json(self) -> dict:
        return {
            "finish": self.finish,
            "winning_team": self.winning_team,
            "gain": self.gain,
            "levels_after": self.levels_after,
            "game_won": self.game_won,
        }


@dataclass
class Game:
    seed: int | None = None
    levels: list[int] = field(default_factory=lambda: [2, 2])
    level_team: int = 0
    hand_number: int = 0
    phase: Phase = Phase.HAND_OVER
    hands: list[list[int]] = field(default_factory=lambda: [[], [], [], []])
    finished: list[int] = field(default_factory=list)
    turn: int = 0
    trick: list[Play] = field(default_factory=list)  # plays and passes in the current trick
    last_play: Play | None = None  # last non-pass play in the current trick
    passes: int = 0
    hand_plays: list[Play] = field(default_factory=list)  # every play this hand, in order
    tributes: list[Tribute] = field(default_factory=list)
    anti_tribute: bool = False
    pending_returns: dict[int, int] = field(default_factory=dict)  # receiver -> payer
    lead_after_tribute: int = 0
    results: list[HandResult] = field(default_factory=list)
    winner: int | None = None

    def __post_init__(self) -> None:
        self.rng = random.Random(self.seed)

    # ------------------------------------------------------------------ helpers
    @property
    def level(self) -> int:
        return self.levels[self.level_team]

    def active(self, seat: int) -> bool:
        return seat not in self.finished

    def to_beat(self) -> Combo | None:
        return self.last_play.combo if self.last_play else None

    def legal_moves(self, seat: int) -> list[Move]:
        if self.phase != Phase.PLAY or seat != self.turn:
            return []
        return legal_moves(self.hands[seat], self.level, self.to_beat())

    def can_pass(self, seat: int) -> bool:
        return self.phase == Phase.PLAY and seat == self.turn and self.last_play is not None

    def returnable_cards(self, seat: int) -> list[int]:
        if seat not in self.pending_returns:
            return []
        low = [c for c in self.hands[seat] if not is_joker(c) and rank(c) <= MAX_RETURN_RANK]
        return low or list(self.hands[seat])

    # --------------------------------------------------------------- hand setup
    def start_hand(self) -> None:
        if self.phase == Phase.GAME_OVER:
            raise IllegalAction("game is over")
        if self.phase != Phase.HAND_OVER:
            raise IllegalAction("hand in progress")
        deck = list(range(NUM_CARDS))
        self.rng.shuffle(deck)
        self.hands = [sorted(deck[i * HAND_SIZE : (i + 1) * HAND_SIZE]) for i in range(4)]
        self.hand_number += 1
        self.finished = []
        self.trick = []
        self.last_play = None
        self.passes = 0
        self.hand_plays = []
        self.tributes = []
        self.anti_tribute = False
        self.pending_returns = {}

        if not self.results:
            self.level_team = self.rng.randrange(2)
            self._begin_play(self.rng.randrange(4))
            return
        self._setup_tribute(self.results[-1].finish)

    def _setup_tribute(self, finish: list[int]) -> None:
        first, second, third, last = finish
        double = team_of(first) == team_of(second)
        payers = [third, last] if double else [last]
        big_jokers = sum(1 for p in payers for c in self.hands[p] if rank(c) == BIG_JOKER)
        if big_jokers >= 2:
            self.anti_tribute = True
            self._begin_play(first)
            return

        gifts = {p: self._tribute_card(p) for p in payers}
        if double:
            v3, v4 = (card_value(gifts[p], self.level) for p in (third, last))
            if v3 > v4:
                pairs = [(third, first), (last, second)]
                leader = third
            elif v4 > v3:
                pairs = [(last, first), (third, second)]
                leader = last
            else:
                pairs = [(last, first), (third, second)]
                leader = (first + 1) % 4  # the payer to the first-place player's left
        else:
            pairs = [(last, first)]
            leader = last

        for payer, receiver in pairs:
            card = gifts[payer]
            self.hands[payer].remove(card)
            self.hands[receiver].append(card)
            self.hands[receiver].sort()
            self.tributes.append(Tribute(payer, receiver, card))
            self.pending_returns[receiver] = payer
        self.lead_after_tribute = leader
        self.phase = Phase.RETURN_TRIBUTE

    def _tribute_card(self, seat: int) -> int:
        """The payer's highest card, never a wild."""
        options = [c for c in self.hands[seat] if not is_wild(c, self.level)]
        return max(options, key=lambda c: sort_key(c, self.level))

    def return_tribute(self, seat: int, card: int) -> None:
        if self.phase != Phase.RETURN_TRIBUTE or seat not in self.pending_returns:
            raise IllegalAction("no tribute to return")
        if card not in self.returnable_cards(seat):
            raise IllegalAction(f"must return a card of rank {MAX_RETURN_RANK} or lower")
        payer = self.pending_returns.pop(seat)
        self.hands[seat].remove(card)
        self.hands[payer].append(card)
        self.hands[payer].sort()
        for t in self.tributes:
            if t.receiver == seat:
                t.returned = card
        if not self.pending_returns:
            self._begin_play(self.lead_after_tribute)

    def _begin_play(self, leader: int) -> None:
        self.phase = Phase.PLAY
        self.turn = leader

    # -------------------------------------------------------------------- play
    def resolve_play(self, seat: int, cards: list[int], combo: Combo | None = None) -> Combo:
        """Validate a play and return the combo it would be played as."""
        if self.phase != Phase.PLAY:
            raise IllegalAction("not in play phase")
        if seat != self.turn:
            raise IllegalAction("not your turn")
        if not cards or len(set(cards)) != len(cards) or not set(cards) <= set(self.hands[seat]):
            raise IllegalAction("you don't hold those cards")
        options = [c for c in classify(cards, self.level) if beats(c, self.to_beat())]
        if combo is not None:
            if combo not in options:
                raise IllegalAction("those cards can't be played as that combo")
            return combo
        if not options:
            raise IllegalAction("not a legal play")
        if len(options) > 1:
            raise AmbiguousPlay(options)
        return options[0]

    def play(self, seat: int, cards: list[int], combo: Combo | None = None) -> Combo:
        combo = self.resolve_play(seat, list(cards), combo)
        for c in cards:
            self.hands[seat].remove(c)
        p = Play(seat, combo, tuple(sorted(cards, key=lambda c: sort_key(c, self.level))))
        self.trick.append(p)
        self.hand_plays.append(p)
        self.last_play = p
        self.passes = 0
        if not self.hands[seat]:
            self.finished.append(seat)
            if self._hand_is_decided():
                self._finish_hand()
                return combo
        self.turn = self._next_active(seat)
        return combo

    def play_move(self, seat: int, move: Move) -> Combo:
        return self.play(seat, list(move.cards), move.combo)

    def pass_turn(self, seat: int) -> None:
        if self.phase != Phase.PLAY or seat != self.turn:
            raise IllegalAction("not your turn")
        if self.last_play is None:
            raise IllegalAction("you must lead")
        p = Play(seat, None)
        self.trick.append(p)
        self.hand_plays.append(p)
        self.passes += 1
        last = self.last_play.seat
        needed = sum(1 for s in range(4) if self.active(s) and s != last)
        if self.passes >= needed:
            leader = last if self.active(last) else partner_of(last)
            self.trick = []
            self.last_play = None
            self.passes = 0
            self.turn = leader
        else:
            self.turn = self._next_active(seat)

    def _next_active(self, seat: int) -> int:
        for i in range(1, 5):
            s = (seat + i) % 4
            if self.active(s):
                return s
        raise AssertionError("no active players")

    def _hand_is_decided(self) -> bool:
        return any(all(s in self.finished for s in (t, t + 2)) for t in (0, 1))

    def _finish_hand(self) -> None:
        start = self.finished[-1]
        for i in range(1, 5):
            s = (start + i) % 4
            if s not in self.finished:
                self.finished.append(s)
        finish = list(self.finished)
        win_team = team_of(finish[0])
        partner_place = finish.index(partner_of(finish[0]))
        gain = LEVEL_GAIN[partner_place]
        game_won = (
            self.levels[win_team] == ACE and self.level_team == win_team and partner_place != 3
        )
        if not game_won:
            self.levels[win_team] = min(ACE, self.levels[win_team] + gain)
        self.level_team = win_team
        self.trick = []
        self.last_play = None
        self.results.append(HandResult(finish, win_team, gain, list(self.levels), game_won))
        if game_won:
            self.winner = win_team
            self.phase = Phase.GAME_OVER
        else:
            self.phase = Phase.HAND_OVER

    # ------------------------------------------------------------- observation
    def observation(self, seat: int | None) -> dict:
        """What ``seat`` may see. ``None`` gives a spectator view (no hands)."""
        level = self.level
        hand = (
            sorted(self.hands[seat], key=lambda c: sort_key(c, level)) if seat is not None else []
        )
        return {
            "seat": seat,
            "phase": self.phase.value,
            "hand_number": self.hand_number,
            "level": level,
            "level_team": self.level_team,
            "levels": list(self.levels),
            "hand": hand,
            "wilds": [c for c in hand if is_wild(c, level)],
            "card_counts": [len(h) for h in self.hands],
            "finished": list(self.finished),
            "turn": self.turn if self.phase == Phase.PLAY else None,
            "trick": [p.to_json(level) for p in self.trick],
            "last_play": self.last_play.to_json(level) if self.last_play else None,
            "hand_plays": [p.to_json(level) for p in self.hand_plays],
            "tributes": [t.to_json() for t in self.tributes],
            "anti_tribute": self.anti_tribute,
            "pending_returns": {str(k): v for k, v in self.pending_returns.items()},
            "returnable": self.returnable_cards(seat) if seat is not None else [],
            "can_pass": self.can_pass(seat) if seat is not None else False,
            "results": [r.to_json() for r in self.results],
            "winner": self.winner,
        }

from guandan.cards import SUITS

_RANKS = {"J": 11, "Q": 12, "K": 13, "A": 14}


def card(name: str, deck: int = 0) -> int:
    """'5H' -> id, 'TS' or '10S' for ten, 'SJ'/'BJ' for jokers."""
    if name == "SJ":
        return deck * 54 + 52
    if name == "BJ":
        return deck * 54 + 53
    r, s = name[:-1], name[-1]
    r = 10 if r in ("T", "10") else _RANKS.get(r) or int(r)
    return deck * 54 + (r - 2) * 4 + SUITS.index(s)


def cards(spec: str) -> list[int]:
    """Space-separated names; repeated names use the second deck."""
    out, seen = [], {}
    for n in spec.split():
        d = seen.get(n, 0)
        seen[n] = d + 1
        out.append(card(n, d))
    return out
